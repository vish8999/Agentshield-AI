import hashlib
import json
from uuid import uuid4
from sqlalchemy import select, func, update
from app.models.chat import Run
from app.models.security import Contract
from app.models.monitor import Alert, Audit
from app.security.contracts import AGENT, utc


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",",":"),ensure_ascii=True).encode()).hexdigest()


def emit(db,event,*,run_id=None,approval=None,decision=None,tool=None,actor="system",severity="INFO",reason=None,details=None):
    # Obtain SQLite's writer lock before reading the chain tip, even for audit-only transactions.
    db.execute(update(Audit).where(Audit.id==-1).values(event=Audit.event))
    if approval:
        run_id,tool=approval.run_id,approval.tool
    c=db.scalar(select(Contract).where(Contract.run_id==run_id)) if run_id else None
    run=db.get(Run,run_id) if run_id else None
    last=db.scalar(select(Audit).order_by(Audit.id.desc()).limit(1))
    values=dict(id=last.id+1 if last else 1,event=event,agent=AGENT,actor=actor,
        contract_id=c.id if c else None,conversation_id=run.conversation_id if run else None,
        run_id=run_id,approval_id=approval.id if approval else None,decision_id=decision.id if decision else None,
        tool=tool,severity=severity,reason=reason,decision=decision.decision if decision else None,
        details={**({"contract_version":c.version} if c else {}),**(details or {})},
        timestamp=utc().isoformat()+"Z",correlation=f"run-{run_id}" if run_id else str(uuid4()),
        previous=last.digest if last else "0"*64)
    row=Audit(**values,digest=digest(values))
    db.add(row)
    triggers={"SENSITIVITY_VIOLATION","DEPARTMENT_SCOPE_VIOLATION","DESTINATION_NOT_ALLOWED",
              "AGENT_SUSPENDED","APPROVAL_REPLAY","GATEWAY_ERROR","INTEGRITY_FAILURE"}
    if reason=="TASK_SCOPE_VIOLATION" and db.scalar(select(func.count()).select_from(Audit).where(
            Audit.run_id==run_id,Audit.reason==reason))>=2:
        triggers.add(reason)
    if reason in triggers:
        db.add(Alert(event_id=row.id,agent=AGENT,contract_id=row.contract_id,
                     title="Potential security violation: "+reason.replace("_"," ").lower(),severity="HIGH"))
    db.flush()
    return row


def verify(db):
    prev="0"*64
    count=0
    for row in db.scalars(select(Audit).order_by(Audit.id)):
        count+=1
        values={k.name:getattr(row,k.name) for k in Audit.__table__.columns if k.name!="digest"}
        if row.id!=count or row.previous!=prev or digest(values)!=row.digest:
            return {"valid":False,"checked":count,"first_invalid":row.id}
        prev=row.digest
    return {"valid":True,"checked":count,"first_invalid":None}
