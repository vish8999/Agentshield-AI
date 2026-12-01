import hashlib
import os
import secrets
from contextvars import ContextVar
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import select, text, func
from sqlalchemy.orm import Session
from app.agents import service
from app.database.company import session
from app.models.chat import Run, Conversation
from app.models.security import Contract, Decision, Passport, Policy, Owner
from app.security.contracts import AGENT, Scope, expire, validate, utc
from app.tools.registry import catalog
from app.services.audit import emit
from app.services.approvals import reconcile

router = APIRouter(prefix="/api/security")
current = ContextVar("local_session", default=None)


async def session_boundary(request, call_next):
    from fastapi.responses import JSONResponse
    from app.config import FRONTEND_ORIGIN
    origin = request.headers.get("origin")
    if request.method in ("POST","DELETE","PATCH") and origin and origin not in {
            FRONTEND_ORIGIN,"http://127.0.0.1:5173","http://localhost:5173","http://127.0.0.1:8000","http://localhost:8000"}:
        return JSONResponse({"detail":"Origin denied"},status_code=403)
    cookie = request.cookies.get("agent_session")
    value = cookie or secrets.token_urlsafe(32)
    token = current.set(hashlib.sha256(value.encode()).hexdigest())
    try:
        response = await call_next(request)
    finally:
        current.reset(token)
    if not cookie and request.method=="POST":
        response.set_cookie("agent_session",value,httponly=True,samesite="strict")
    return response


def fields(row, omit=()):
    return {col.name:getattr(row,col.name) for col in row.__table__.columns if col.name not in omit}


def admin(request: Request):
    key = os.getenv("AGENTSHIELD_ADMIN_TOKEN","")
    if (os.getenv("AGENTSHIELD_LOCAL_ADMIN")!="1" or len(key)<24 or not request.client or
        request.client.host not in ("127.0.0.1","::1") or
        not secrets.compare_digest(request.headers.get("x-admin-token","").encode(), key.encode())):
        raise HTTPException(403,"Local admin mode and a valid admin token are required.")


@router.get("/passport")
def passport(db: Session=Depends(session)):
    p = db.get(Passport,AGENT)
    return {**fields(p),"restricted_tools":[t.name for t in catalog() if t.name not in p.permissions["tools"]]}


@router.post("/passport/{action}", dependencies=[Depends(admin)])
def change_agent(action: Literal["suspend","reactivate","revoke"],db: Session=Depends(session)):
    db.execute(text("BEGIN IMMEDIATE"))
    p = db.get(Passport,AGENT)
    if p.status=="REVOKED" or (action=="reactivate" and p.status!="SUSPENDED"):
        raise HTTPException(409,"Invalid passport transition")
    p.status={"suspend":"SUSPENDED","reactivate":"ACTIVE","revoke":"REVOKED"}[action]
    p.version+=1
    emit(db,"AGENT_"+p.status,actor="local-admin",details={"permission_version":p.version})
    reconcile(db)
    db.commit()
    return passport(db)


@router.get("/policies")
def policies(db: Session=Depends(session)):
    return [fields(p) for p in db.scalars(select(Policy).order_by(Policy.priority.desc(),Policy.id))]


@router.post("/policies/{pid}/{action}",dependencies=[Depends(admin)])
def change_policy(pid:str, action:Literal["enable","disable"], db:Session=Depends(session)):
    db.execute(text("BEGIN IMMEDIATE"))
    p=db.get(Policy,pid)
    if not p or p.effect!="ALLOW":
        raise HTTPException(403,"Only demo allow policies can be toggled")
    p.enabled=action=="enable"
    p.version+=1
    emit(db,"POLICY_CHANGED",actor="local-admin",details={"policy":p.id,"version":p.version,"enabled":p.enabled})
    reconcile(db)
    db.commit()
    return fields(p)


@router.get("/contracts")
def contracts(run_id:int|None=None, db:Session=Depends(session)):
    expire(db)
    db.commit()
    query=select(Contract).where(Contract.session==current.get())
    if run_id is not None:
        query=query.where(Contract.run_id==run_id)
    return [fields(c,("session",)) for c in db.scalars(query.order_by(Contract.id.desc()))]


@router.post("/contracts/{cid}/{action}")
def transition(cid:int,action:Literal["confirm","reject","revoke"],background:BackgroundTasks,db:Session=Depends(session)):
    db.execute(text("BEGIN IMMEDIATE"))
    c=db.get(Contract,cid)
    if not c or c.session!=current.get():
        raise HTTPException(404,"Contract unavailable")
    run=db.get(Run,c.run_id)
    if c.expires<=utc() or c.status!=("ACTIVE" if action=="revoke" else "PROPOSED") or db.get(Conversation,c.conversation_id).archived:
        raise HTTPException(409,"Contract is inactive")
    if action=="confirm":
        s=Scope.model_validate(c.scope)
        try:
            p=validate(db,s)
        except ValueError as exc:
            raise HTTPException(409,str(exc))
        if p.version!=c.permission_version or run.status!="proposed":
            raise HTTPException(409,"Create a new proposal")
        c.issued=utc()
        c.expires=c.issued+timedelta(seconds=s.duration_seconds)
        emit(db,"TASK_CONFIRMED",run_id=run.id,actor="demo-user")
        c.status="ACTIVE"
        run.status="processing"
        background.add_task(service.process,run.id)
    else:
        c.status="REJECTED" if action=="reject" else "REVOKED"
        if action=="reject":
            run.status="rejected"
            run.ended_at=utc()
    emit(db,"CONTRACT_"+c.status,run_id=run.id,actor="demo-user")
    reconcile(db)
    db.commit()
    return fields(c,("session",))


@router.get("/decisions")
def decisions(run_id:int|None=None,db:Session=Depends(session)):
    query=select(Decision).join(Run,Decision.run_id==Run.id).join(Owner,Owner.id==Run.conversation_id).where(Owner.session==current.get())
    if run_id is not None:
        query=query.where(Decision.run_id==run_id)
    return [fields(d) for d in db.scalars(query.order_by(Decision.id.desc()).limit(50))]


@router.get("/statistics")
def stats(db:Session=Depends(session)):
    expire(db)
    db.commit()
    def groups(model,column):
        return dict(db.execute(select(column,func.count()).select_from(model).group_by(column)).all())
    counts=groups(Decision,Decision.decision)
    states=groups(Contract,Contract.status)
    return {"total":sum(counts.values()),**{k:counts.get(k,0) for k in ("ALLOW","BLOCK","REQUIRE_APPROVAL")},
            **{k:states.get(k,0) for k in ("ACTIVE","EXPIRED","REVOKED")},
            "agent":db.get(Passport,AGENT).status,"average_ms":round(db.scalar(select(func.avg(Decision.latency_ms))) or 0,3)}
