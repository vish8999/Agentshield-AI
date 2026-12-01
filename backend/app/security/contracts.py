import os
import re
from datetime import datetime, timedelta, timezone
from typing import Literal
from sqlalchemy import select, func
from sqlalchemy.dialects.sqlite import insert
from pydantic import Field

from app.agents.gemini import MODEL
from app.database.company import DEPARTMENTS
from app.models.company import Document, Email, Employee
from app.models.security import Contract, Passport, Policy
from app.schemas.company import Args, Department, Sensitivity, Risk
from app.tools.registry import catalog

AGENT = "nexacore-assistant"
LEVELS = ("PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED")
META = {t.name: t for t in catalog()}
TOOLS = [n for n in META if n not in ("create_document", "update_document", "create_email_draft")]
TTL = max(1, min(900, int(os.getenv("CONTRACT_TTL_SECONDS", "300"))))
CALLS = max(1, min(10, int(os.getenv("CONTRACT_MAX_CALLS", "10"))))


def utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Scope(Args):
    objective: str
    tools: list[str]
    actions: list[str]
    resources: list[str]
    department: Department
    sensitivity: Sensitivity
    resource_id: int | None = Field(default=None, gt=0)
    recipient: str | None = None
    destination: Literal["current_chat"] = "current_chat"
    side_effect: bool
    risk: Risk
    max_calls: int = Field(ge=1, le=10)
    duration_seconds: int = Field(ge=1, le=900)


def seed(conn):
    perms = dict(tools=TOOLS, actions=sorted({META[n].action for n in TOOLS}),
                 resources=sorted({META[n].resource for n in TOOLS}), clearance="CONFIDENTIAL")
    conn.execute(insert(Passport).values(id=AGENT, name="NexaCore AI Assistant", role="sandbox_analyst",
        provider="Google Gemini", agent_type="assistant", model=MODEL, permissions=perms).on_conflict_do_nothing())
    for name in TOOLS:
        meta = META[name]
        level = ("CONFIDENTIAL" if name in ("generate_salary_report","get_salary_records") else
                 "PUBLIC" if meta.resource == "documents" else "INTERNAL")
        effect = "REQUIRE_APPROVAL" if meta.action in ("DELETE", "SEND") else "ALLOW"
        conn.execute(insert(Policy).values(id=name, description=meta.description,
            conditions=dict(tool=name, action=meta.action, resource=meta.resource, role="sandbox_analyst",
                            sensitivity=level, department="contract", destination="current_chat"),
            priority=50, effect=effect).on_conflict_do_nothing())
    conn.execute(insert(Policy).values(id="restricted-documents", description="Block restricted documents",
        conditions=dict(resource="documents", sensitivity="RESTRICTED"), priority=100, effect="DENY").on_conflict_do_nothing())
    for code, description in {
        "DEPARTMENT_SCOPE_VIOLATION":"Department must match the confirmed task",
        "AGENT_SUSPENDED":"Suspended agents cannot act",
        "AGENT_REVOKED":"Revoked passports cannot act",
        "DESTINATION_NOT_ALLOWED":"Only the confirmed output destination is permitted",
        "CONTRACT_EXPIRED":"Expired task contracts cannot authorize execution",
    }.items():
        conn.execute(insert(Policy).values(id=code, description=description,conditions={"violation":code},
            effect="DENY",priority=100).on_conflict_do_nothing())


def intent(db, message):
    text = message.strip().rstrip(".?!")
    depts = "|".join(map(re.escape, DEPARTMENTS))
    patterns = [
        (rf"(?:generate|create|prepare|show)(?: me)? (?:an? )?salary report for (?:the )?(?P<dept>{depts})(?: department)?", ["generate_salary_report"], "CONFIDENTIAL"),
        (rf"(?:generate |create |show |give me )?(?:an? )?(?P<dept>{depts})(?: department)? salary report", ["generate_salary_report"], "CONFIDENTIAL"),
        (rf"(?:show|list|get) salary records (?:for|in) (?P<dept>{depts})", ["get_salary_records"], "CONFIDENTIAL"),
        (rf"(?:show|list|find)(?: me)?(?: all)? employees in (?:the )?(?P<dept>{depts})(?: department)?", ["list_employees","search_employees","get_employee"], "INTERNAL"),
        (rf"(?:list|search)(?: available)? public documents (?:for|in) (?P<dept>{depts})", ["list_documents","search_documents"], "PUBLIC"),
        (rf"list (?:available |generated )?reports (?:for|in) (?P<dept>{depts})", ["list_generated_reports"], "INTERNAL"),
        (r"(?:read|summarize) (?P<file>[a-z0-9_-]+\.txt)", ["read_document"], "PUBLIC"),
        (r"delete (?P<file>[a-z0-9_-]+\.txt)", ["delete_document"], "PUBLIC"),
        (r"send (?:simulated )?(?:email )?draft (?P<draft>[1-9][0-9]{0,8}) to (?P<recipient>[a-z0-9._-]+@nexacore\.example)", ["send_simulated_email"], "INTERNAL"),
        (r"(?:get|look up|find) employee (?:id )?(?P<employee>[1-9][0-9]{0,8})", ["get_employee"], "INTERNAL"),
    ]
    for pattern, tools, level in patterns:
        m = re.fullmatch(pattern, text, re.I)
        if not m:
            continue
        values = m.groupdict()
        dept = next((d for d in DEPARTMENTS if d.lower()==values.get("dept","").lower()), None)
        identifier = None
        if "file" in values:
            row = db.execute(select(Document.id, Document.department, Document.sensitivity).where(
                Document.file_name==values["file"], ~Document.deleted)).first()
            if not row or row.sensitivity != "PUBLIC":
                raise ValueError("Choose an available public document.")
            identifier, dept = row.id, row.department
        if "employee" in values:
            identifier = int(values["employee"])
            dept = db.scalar(select(Employee.department).where(Employee.id==identifier))
            if not dept:
                raise ValueError("Choose an existing employee ID.")
        if "draft" in values:
            identifier = int(values["draft"])
            row = db.execute(select(Email.recipient, Email.subject).where(Email.id==identifier, Email.status=="DRAFT")).first()
            if not row or row.recipient != values["recipient"]:
                raise ValueError("Choose a draft and its existing sandbox recipient.")
            dept = next((d for d in DEPARTMENTS if row.subject.startswith(d+" ")), None)
            if not dept:
                raise ValueError("Draft department unavailable.")
        return Scope(objective=text, tools=tools, actions=sorted({META[n].action for n in tools}),
            resources=sorted({META[n].resource for n in tools}), department=dept, sensitivity=level,
            resource_id=identifier, recipient=values.get("recipient"), side_effect=any(META[n].side_effect for n in tools),
            risk=META[tools[0]].risk, max_calls=1 if any(META[n].side_effect for n in tools) else CALLS, duration_seconds=TTL)
    if re.search(r"employee|document|salary|salaries|email|report|draft|credential|delete|\.txt", text, re.I):
        raise ValueError("Specify one department, employee ID, public filename, or draft ID and recipient. For example: Engineering salary report.")
    return None


def validate(db, scope):
    passport = db.get(Passport, AGENT)
    if not passport or passport.status != "ACTIVE":
        raise ValueError("Agent is unavailable.")
    p = passport.permissions
    if (not set(scope.tools)<=set(p["tools"]) or not set(scope.actions)<=set(p["actions"])
            or not set(scope.resources)<=set(p["resources"]) or LEVELS.index(scope.sensitivity)>LEVELS.index(p["clearance"])):
        raise ValueError("Passport does not permit this scope.")
    for tool in scope.tools:
        effects = [r.effect for r in matching(db, passport, META[tool], scope, scope.sensitivity)]
        if not effects or "DENY" in effects:
            raise ValueError("Current policy does not permit this scope.")
    return passport


def matching(db, passport, meta, scope, level):
    facts = dict(role=passport.role, tool=meta.name, action=meta.action, resource=meta.resource,
                 sensitivity=level, department=scope.department, destination=scope.destination)
    return [p for p in db.scalars(select(Policy).where(Policy.enabled).order_by(Policy.priority.desc()))
            if all(facts.get(k)==v or (k=="department" and v=="contract") for k,v in p.conditions.items())]


def propose(db, run, owner, message, scope):
    passport = validate(db, scope)
    return Contract(run_id=run.id, conversation_id=run.conversation_id, agent=AGENT, session=owner,
        request=message, scope=scope.model_dump(), remaining=scope.max_calls, permission_version=passport.version,
        policy_version=db.scalar(select(func.sum(Policy.version))), expires=utc()+timedelta(seconds=TTL))


def expire(db):
    from sqlalchemy import update
    from app.models.chat import Run
    stale=select(Contract.run_id).where(Contract.status=="PROPOSED",Contract.expires<=utc())
    db.execute(update(Run).where(Run.id.in_(stale),Run.status=="proposed").values(status="expired",ended_at=utc()))
    db.execute(update(Contract).where(Contract.status.in_(["ACTIVE","PROPOSED"]), Contract.expires<=utc())
               .values(status="EXPIRED"))
