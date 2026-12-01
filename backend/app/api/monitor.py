import hashlib
import hmac
import os
import time
from datetime import date
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.agents import service
from app.api.security import admin, current, fields
from app.database import company
from app.models.chat import Run
from app.models.monitor import Alert, Approval, Audit
from app.models.security import Contract, Owner, Passport
from app.security.contracts import AGENT, utc
from app.services import approvals, audit
from app.services.executor import ToolExecutor

router=APIRouter(prefix="/api/monitor")


class Review(BaseModel):
    model_config=ConfigDict(extra="forbid")
    comment:str=Field(default="",max_length=240)


def signature(expiry):
    return hmac.new(os.environ["AGENTSHIELD_ADMIN_TOKEN"].encode(),
        f"review:{current.get()}:{expiry}".encode(),hashlib.sha256).hexdigest()


def authorized(request):
    if (os.getenv("AGENTSHIELD_LOCAL_ADMIN")!="1" or len(os.getenv("AGENTSHIELD_ADMIN_TOKEN",""))<24 or
        not request.client or request.client.host not in ("127.0.0.1","::1")):
        return False
    expiry,_,mac=request.cookies.get("review_session","").partition(".")
    return expiry.isascii() and expiry.isdigit() and len(expiry)<=11 and int(expiry)>time.time() and hmac.compare_digest(signature(expiry),mac.encode("ascii",errors="ignore").decode())


def reviewer(request:Request):
    if not authorized(request) or request.headers.get("x-review-intent")!="review":
        raise HTTPException(403,"An authenticated local review session is required.")


@router.post("/session",dependencies=[Depends(admin)])
def login(response:Response):
    expiry=int(time.time())+900
    response.set_cookie("review_session",f"{expiry}.{signature(expiry)}",httponly=True,samesite="strict",max_age=900)
    return {"reviewer":"local-admin","expires_in":900}


@router.get("/session")
def identity(request:Request):
    return {"authenticated":authorized(request)}


def owned(query,model,request):
    if authorized(request):
        return query
    return query.where(model.conversation_id.in_(select(Owner.id).where(Owner.session==current.get())))


def refresh(db):
    db.execute(text("BEGIN IMMEDIATE"))
    approvals.reconcile(db)
    db.commit()


def public(a):
    return fields(a,("session","payload","fingerprint","comment"))


@router.get("/approvals")
def listing(request:Request,status:str|None=None,run_id:int|None=None,offset:int=Query(0,ge=0),
            limit:int=Query(25,ge=1,le=100),db:Session=Depends(company.session)):
    refresh(db)
    q=owned(select(Approval),Approval,request)
    if status=="APPROVED":
        q=q.where(Approval.reviewed.is_not(None),Approval.status.in_(["APPROVED","EXECUTING","EXECUTED","FAILED"]))
    elif status:
        q=q.where(Approval.status==status)
    if run_id:
        q=q.where(Approval.run_id==run_id)
    return [public(a) for a in db.scalars(q.order_by(Approval.id.desc()).offset(offset).limit(limit))]


@router.get("/approvals/{aid}")
def detail(aid:int,request:Request,db:Session=Depends(company.session)):
    refresh(db)
    a=db.scalar(owned(select(Approval).where(Approval.id==aid),Approval,request))
    if not a:
        raise HTTPException(404,"Request unavailable")
    return public(a)


def resume(aid):
    with Session(company.engine) as db:
        a=db.get(Approval,aid)
        if not a or a.status!="APPROVED":
            return
        name,args,rid=a.tool,a.payload,a.run_id
    try:
        result=ToolExecutor(company.engine).execute(name,args,run_id=rid,approval_id=aid)
    except Exception:
        with Session(company.engine) as db:
            db.execute(text("BEGIN IMMEDIATE"))
            a=db.get(Approval,aid)
            if a.status=="APPROVED":
                approvals.close(db,a,"FAILED")
            db.commit()
        return
    service.process(rid,{"tool":name,"result":jsonable_encoder(result)})


@router.post("/approvals/{aid}/{action}",dependencies=[Depends(reviewer)])
def review(aid:int,action:Literal["approve","reject","cancel"],body:Review,background:BackgroundTasks,db:Session=Depends(company.session)):
    db.execute(text("BEGIN IMMEDIATE"))
    approvals.reconcile(db)
    a=db.get(Approval,aid)
    if not a:
        raise HTTPException(404,"Request unavailable")
    if a.status!="PENDING":
        audit.emit(db,"REVIEW_REFUSED",approval=a,reason="APPROVAL_REPLAY",severity="HIGH",actor="local-admin")
        db.commit()
        raise HTTPException(409,"Request is no longer pending")
    a.reviewer="local-admin"
    a.comment=body.comment
    a.reviewed=utc()
    if action=="approve":
        a.status="APPROVED"
        audit.emit(db,"APPROVAL_GRANTED",approval=a,actor="local-admin")
        background.add_task(resume,a.id)
    else:
        approvals.close(db,a,"REJECTED" if action=="reject" else "CANCELLED")
    result=public(a)
    db.commit()
    return result


@router.get("/events")
def events(request:Request,search:str="",agent:str="",tool:str="",event:str="",severity:str="",decision:str="",
           start:date|None=None,end:date|None=None,contract_id:int|None=None,run_id:int|None=None,
           offset:int=Query(0,ge=0),limit:int=Query(25,ge=1,le=100),db:Session=Depends(company.session)):
    q=owned(select(Audit),Audit,request)
    for column,value in ((Audit.agent,agent),(Audit.tool,tool),(Audit.event,event),(Audit.severity,severity),
                         (Audit.decision,decision),(Audit.contract_id,contract_id),(Audit.run_id,run_id)):
        if value:q=q.where(column==value)
    if search:q=q.where(Audit.event.icontains(search,autoescape=True)|Audit.reason.icontains(search,autoescape=True)|Audit.tool.icontains(search,autoescape=True))
    if start:q=q.where(Audit.timestamp>=start.isoformat())
    if end:q=q.where(Audit.timestamp<=end.isoformat()+"T23:59:59.999999Z")
    return [fields(e) for e in db.scalars(q.order_by(Audit.id.desc()).offset(offset).limit(limit))]


@router.get("/events/{eid}")
def event_detail(eid:int,request:Request,db:Session=Depends(company.session)):
    row=db.scalar(owned(select(Audit).where(Audit.id==eid),Audit,request))
    if not row:raise HTTPException(404,"Event unavailable")
    return fields(row)


@router.get("/replay/{kind}/{identifier}")
def replay(kind:Literal["run","conversation","contract","approval"],identifier:int,request:Request,db:Session=Depends(company.session)):
    col={"run":Audit.run_id,"conversation":Audit.conversation_id,"contract":Audit.contract_id,"approval":Audit.approval_id}[kind]
    q=owned(select(Audit),Audit,request)
    if kind=="approval":
        q=q.where(Audit.run_id==select(Approval.run_id).where(Approval.id==identifier).scalar_subquery())
    elif kind=="contract":
        q=q.where(Audit.run_id==select(Contract.run_id).where(Contract.id==identifier).scalar_subquery())
    else:q=q.where(col==identifier)
    return [fields(e) for e in db.scalars(q.order_by(Audit.id))]


@router.post("/verify",dependencies=[Depends(reviewer)])
def verify(db:Session=Depends(company.session)):
    db.execute(text("BEGIN IMMEDIATE"))
    result=audit.verify(db)
    if not result["valid"]:
        audit.emit(db,"INTEGRITY_FAILED",actor="local-admin",reason="INTEGRITY_FAILURE",severity="CRITICAL")
    db.commit()
    return result


@router.get("/alerts")
def alerts(request:Request,db:Session=Depends(company.session)):
    if not authorized(request):raise HTTPException(403,"Reviewer session required")
    return [fields(a) for a in db.scalars(select(Alert).order_by(Alert.id.desc()).limit(100))]


@router.post("/alerts/{aid}/ack",dependencies=[Depends(reviewer)])
def acknowledge(aid:int,db:Session=Depends(company.session)):
    a=db.get(Alert,aid)
    if not a:raise HTTPException(404,"Alert unavailable")
    a.acknowledged=True
    audit.emit(db,"ALERT_ACKNOWLEDGED",actor="local-admin",details={"alert_id":aid})
    db.commit()
    return {"acknowledged":True}


@router.post("/emergency-stop",dependencies=[Depends(reviewer)])
def emergency(db:Session=Depends(company.session)):
    db.execute(text("BEGIN IMMEDIATE"))
    p=db.get(Passport,AGENT)
    if p.status!="REVOKED":p.status="SUSPENDED"
    p.version+=1
    audit.emit(db,"EMERGENCY_STOP",actor="local-admin",severity="CRITICAL")
    for c in db.scalars(select(Contract).where(Contract.status.in_(["ACTIVE","PROPOSED"]))):
        c.status="REVOKED"
        audit.emit(db,"CONTRACT_REVOKED",run_id=c.run_id,actor="local-admin")
    approvals.reconcile(db)
    for r in db.scalars(select(Run).where(Run.status.in_(["proposed","processing","waiting_for_approval"]))):
        r.status="cancelled"
        r.error="Emergency stop activated."
        r.ended_at=utc()
        audit.emit(db,"RUN_TERMINATED",run_id=r.id)
    db.commit()
    return {"status":p.status}


@router.get("/statistics")
def statistics(db:Session=Depends(company.session)):
    refresh(db)
    counts=dict(db.execute(select(Approval.status,func.count()).group_by(Approval.status)).all())
    last=db.scalar(select(Audit.event).where(Audit.event.in_(["EMERGENCY_STOP","AGENT_ACTIVE"])).order_by(Audit.id.desc()).limit(1))
    return {**{k:counts.get(k,0) for k in ("PENDING","REJECTED","EXPIRED","EXECUTED")},
            "APPROVED":db.scalar(select(func.count()).select_from(Audit).where(Audit.event=="APPROVAL_GRANTED")),
            "audit_events":db.scalar(select(func.count()).select_from(Audit)),
            "high_alerts":db.scalar(select(func.count()).select_from(Alert).where(Alert.severity.in_(["HIGH","CRITICAL"]))),
            "agent_status":db.get(Passport,AGENT).status,"emergency_stop":last=="EMERGENCY_STOP"}
