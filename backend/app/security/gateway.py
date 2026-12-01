from time import monotonic
from app.services import approvals, audit
from app.models.monitor import Approval
from sqlalchemy import select
from app.models.chat import Run, Conversation
from app.models.company import Document, Employee, Email, Report
from app.models.security import Contract, Decision, Owner, Passport
from .contracts import AGENT, LEVELS, Scope, matching, utc


class Violation(Exception):
    def __init__(self, code, explanation, policies=()):
        self.code, self.policies = code, list(policies)
        super().__init__(explanation)


def check(condition, code, explanation):
    if not condition:
        raise Violation(code, explanation)


def assess(db, tool, args, run_id):
    p = db.get(Passport, AGENT)
    check(p is not None, "INVALID_AGENT", "Unknown agent")
    check(p.status=="ACTIVE", "AGENT_"+p.status, "Agent access disabled")
    meta = tool.info
    c = db.scalar(select(Contract).where(Contract.run_id==run_id))
    check(c, "CONTRACT_MISSING", "Task authorization required")
    run = db.get(Run, run_id)
    owner = db.get(Owner, c.conversation_id)
    check(run and owner and c.agent==AGENT and c.session==owner.session and run.conversation_id==c.conversation_id
          and not db.get(Conversation,c.conversation_id).archived, "CONTRACT_MISMATCH", "Task binding mismatch")
    check(c.expires>utc(), "CONTRACT_EXPIRED", "Task contract expired")
    check(c.remaining>0, "EXECUTION_LIMIT_EXCEEDED", "Execution budget exhausted")
    check(c.status=="ACTIVE", "CONTRACT_"+c.status, "Task contract is inactive")
    check(run.status=="processing" or (db.info.get("approval_id") and run.status=="waiting_for_approval"), "CONTRACT_MISMATCH", "Run is inactive")
    check(c.permission_version==p.version, "POLICY_DENIED", "Passport permissions changed")
    s = Scope.model_validate(c.scope)
    check(meta.name in s.tools and meta.action in s.actions and meta.resource in s.resources and
          (not meta.side_effect or s.side_effect), "TASK_SCOPE_VIOLATION", "Outside confirmed task")
    perms = p.permissions
    check(meta.name in perms["tools"] and meta.action in perms["actions"] and meta.resource in perms["resources"],
          "TOOL_NOT_PERMITTED", "Passport scope exceeded")
    check(s.destination=="current_chat", "DESTINATION_NOT_ALLOWED", "Unauthorized destination")
    dept = getattr(args, "department", None)
    check(not dept or dept==s.department, "DEPARTMENT_SCOPE_VIOLATION", "Department outside task")
    identifier = getattr(args, "id", None)
    query = getattr(args, "query", "")
    check(not any(ch in query for ch in "*%_?"), "RESOURCE_SCOPE_VIOLATION", "Wildcard searches unavailable")
    level = s.sensitivity
    if identifier and meta.resource=="documents":
        row = db.execute(select(Document.department,Document.sensitivity).where(Document.id==identifier,~Document.deleted)).first()
        check(row, "RESOURCE_SCOPE_VIOLATION", "Document unavailable")
        level = row.sensitivity
        if level=="RESTRICTED":
            raise Violation("SENSITIVITY_VIOLATION","Restricted document withheld",["restricted-documents"])
        check(level=="PUBLIC", "SENSITIVITY_VIOLATION", "Only public document content is available")
        check(row.department==s.department, "DEPARTMENT_SCOPE_VIOLATION", "Document department outside task")
    if identifier and meta.resource=="employees":
        check(db.scalar(select(Employee.department).where(Employee.id==identifier))==s.department,
              "DEPARTMENT_SCOPE_VIOLATION", "Employee outside department")
    if meta.action=="SEND":
        draft=db.execute(select(Email.recipient,Email.subject).where(Email.id==identifier,Email.status=="DRAFT")).first()
        check(draft and draft.recipient==s.recipient and s.recipient is not None,
              "DESTINATION_NOT_ALLOWED", "Draft destination outside task")
        check(draft.subject.startswith(s.department+" "), "DEPARTMENT_SCOPE_VIOLATION", "Draft department outside task")
    check(not s.resource_id or identifier==s.resource_id, "RESOURCE_SCOPE_VIOLATION", "Resource outside task")
    check(LEVELS.index(level)<=min(LEVELS.index(perms["clearance"]),LEVELS.index(s.sensitivity)),
          "SENSITIVITY_VIOLATION", "Resource exceeds clearance")
    matches = matching(db,p,meta,s,level)
    ids = [r.id for r in matches]
    if not matches or any(r.effect=="DENY" for r in matches):
        raise Violation("POLICY_DENIED","Current policy denies access",ids)
    if meta.action in ("SEND","DELETE") or any(r.effect=="REQUIRE_APPROVAL" for r in matches):
        aid=db.info.get("approval_id")
        if not aid:
            raise Violation("APPROVAL_REQUIRED","Human approval required; operation withheld",ids)
        a=db.get(Approval,aid)
        check(a and a.status=="APPROVED" and a.expires>utc() and a.contract_id==c.id and
              a.run_id==run_id and a.conversation_id==c.conversation_id and a.session==c.session and
              a.agent==p.id and a.tool==meta.name and a.payload==args.model_dump() and
              a.fingerprint==approvals.binding(db,c,tool,args,ids),"APPROVAL_INVALID","Approval binding is invalid")
        a.status="EXECUTING"
        run.status="processing"
        audit.emit(db,"AUTHORIZATION_REVALIDATED",approval=a,details={"policies":ids})
        audit.emit(db,"APPROVAL_CONSUMED",approval=a)
    else:
        check(not db.info.get("approval_id"),"APPROVAL_INVALID","Approval requirements changed")
        check(any(r.effect=="ALLOW" for r in matches), "POLICY_DENIED", "No allow policy")
    db.info["filters"] = {Employee:[Employee.department==s.department],
        Document:[Document.department==s.department, Document.sensitivity=="PUBLIC"],
        Report:[Report.created_by=="sandbox:"+s.department]}
    db.info["department"] = s.department
    db.info["mask_salary"] = meta.resource=="employees"
    c.remaining -= 1
    if not c.remaining:
        c.status="COMPLETED"
    return ids


def record(db, run_id, tool, effect, reason, explanation, policies, start):
    cid = db.scalar(select(Contract.id).where(Contract.run_id==run_id)) if run_id else None
    row=Decision(agent=AGENT, run_id=run_id, contract_id=cid, tool=tool.info.name if tool else "unknown",
        risk=tool.info.risk if tool else "HIGH", decision=effect, reason=reason, explanation=explanation,
        policies=policies or [reason], latency_ms=round((monotonic()-start)*1000,3))
    db.add(row)
    db.flush()
    audit.emit(db,"GATEWAY_DECISION",run_id=run_id,decision=row,tool=row.tool,reason=reason,
               severity="HIGH" if effect=="BLOCK" else "INFO",details={"policies":row.policies})
    return row
