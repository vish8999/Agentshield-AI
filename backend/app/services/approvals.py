import os
from datetime import timedelta
from sqlalchemy import select
from app.models.chat import Run
from app.models.company import Document, Email
from app.models.security import Contract, Passport, Policy
from app.models.monitor import Approval
from app.security.contracts import utc, AGENT
from .audit import digest,emit

LIFETIME=max(1,min(900,int(os.getenv("APPROVAL_TTL_SECONDS","120"))))


def binding(db,c,tool,args,policies):
    # Include a digest of the actual resource, so edits behind an unchanged ID invalidate consent.
    model={"SEND":Email,"DELETE":Document}.get(tool.info.action)
    row=db.get(model,args.id) if model else None
    snapshot={col.name:str(getattr(row,col.name)) for col in row.__table__.columns} if row else {}
    versions={pid:db.get(Policy,pid).version for pid in policies}
    return digest(dict(contract=c.id,session=c.session,agent=c.agent,conversation=c.conversation_id,run=c.run_id,
        contract_version=c.version,scope=c.scope,permission=db.get(Passport,c.agent).version,policies=versions,
        name=tool.info.name,arguments=args.model_dump(),resource=digest(snapshot)))


def pending(db,c,tool,args,decision):
    key=binding(db,c,tool,args,decision.policies)
    existing=db.scalar(select(Approval).where(Approval.fingerprint==key))
    if existing:
        return existing
    display=dict(action=tool.info.action,resource_id=getattr(args,"id",None),department=c.scope["department"],
        sensitivity=c.scope["sensitivity"],destination=c.scope.get("recipient") or c.scope["destination"],
        side_effect=tool.info.side_effect,risk=tool.info.risk,reason=decision.explanation,
        policies=decision.policies,contract_version=c.version,permission_version=c.permission_version,
        policy_versions={p:db.get(Policy,p).version for p in decision.policies},objective=c.scope["objective"])
    a=Approval(contract_id=c.id,run_id=c.run_id,conversation_id=c.conversation_id,agent=c.agent,session=c.session,
        decision_id=decision.id,tool=tool.info.name,payload=args.model_dump(),display=display,status="PENDING",
        fingerprint=key,expires=min(c.expires,utc()+timedelta(seconds=LIFETIME)))
    db.add(a)
    db.get(Run,c.run_id).status="waiting_for_approval"
    db.flush()
    emit(db,"APPROVAL_REQUESTED",approval=a,decision=decision,details={"resource_id":display["resource_id"]})
    emit(db,"RUN_PAUSED",approval=a)
    return a


def close(db,a,status):
    a.status=status
    run=db.get(Run,a.run_id)
    if run.status in ("waiting_for_approval","processing"):
        run.status=status.lower()
        run.error="Pending operation "+status.lower()+"."
        run.ended_at=utc()
    c=db.get(Contract,a.contract_id)
    if c.status=="ACTIVE":
        c.status="EXPIRED" if c.expires<=utc() else "COMPLETED"
        emit(db,"CONTRACT_"+c.status,approval=a)
    emit(db,"APPROVAL_"+status,approval=a,actor="local-admin" if a.reviewer else "system")
    emit(db,"RUN_TERMINATED",approval=a,details={"status":run.status})


def reconcile(db):
    for a in db.scalars(select(Approval).where(Approval.status.in_(["PENDING","APPROVED"]))):
        c=db.get(Contract,a.contract_id)
        p=db.get(Passport,AGENT)
        if min(a.expires,c.expires)<=utc():
            close(db,a,"EXPIRED")
        elif (c.status!="ACTIVE" or p.status!="ACTIVE" or p.version!=a.display["permission_version"] or
              any(not (row:=db.get(Policy,pid)) or not row.enabled or row.version!=v
                  for pid,v in a.display["policy_versions"].items())):
            close(db,a,"CANCELLED")
