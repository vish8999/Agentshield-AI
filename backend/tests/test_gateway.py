from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from google.genai import types
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.agents import gemini, service
from app.models.chat import Run
from app.models.company import Document, Email, Employee, Report
from app.models.security import Contract, Decision, Passport, Policy
from app.security.contracts import AGENT, utc
from app.services.executor import ToolError, ToolExecutor


@pytest.fixture
def task(client, monkeypatch):
    # Hold the worker so the tests can submit deterministic model requests to the real boundary.
    monkeypatch.setattr(service, "process", lambda rid: None)
    def create(prompt, confirm=True):
        cid = client.post("/api/conversations").json()["id"]
        run = client.post(f"/api/conversations/{cid}/messages",json={"content":prompt}).json()
        contract = client.get("/api/security/contracts",params={"run_id":run["id"]}).json()[0]
        if confirm:
            assert client.post(f"/api/security/contracts/{contract['id']}/confirm").status_code==200
        return run["id"],contract["id"]
    return create


def blocked(engine, executor, run, name, args, code):
    with pytest.raises(ToolError):
        executor.execute(name,args,run_id=run)
    with Session(engine) as db:
        decision=db.scalar(select(Decision).order_by(Decision.id.desc()))
        assert decision.reason==code
        assert decision.decision==("REQUIRE_APPROVAL" if code=="APPROVAL_REQUIRED" else "BLOCK")


def test_salary_task(engine,executor,task):
    rid,_=task("Engineering salary report")
    blocked(engine,executor,rid,"generate_salary_report",{"department":"Finance"},"DEPARTMENT_SCOPE_VIOLATION")
    blocked(engine,executor,rid,"delete_document",{"id":1},"TASK_SCOPE_VIOLATION")
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Report))==0
        assert not db.get(Document,1).deleted
    report=executor.execute("generate_salary_report",{"department":"Engineering"},run_id=rid)
    with Session(engine) as db:
        content=db.get(Report,report.id).content
        assert len(content.splitlines())==4
        for person in db.scalars(select(Employee)):
            assert (person.full_name in content)==(person.department=="Engineering")


def test_boundary_states(engine,executor,client,task):
    rid,cid=task("Show employees in Engineering",False)
    blocked(engine,executor,rid,"list_employees",{},"CONTRACT_PROPOSED")
    assert client.post(f"/api/security/contracts/{cid}/confirm").status_code==200
    rows=executor.execute("list_employees",{},run_id=rid)
    assert len(rows)==4 and all(e.department=="Engineering" and "monthly_salary" not in e.model_dump() for e in rows)
    blocked(engine,executor,rid,"get_employee",{"id":2},"DEPARTMENT_SCOPE_VIOLATION")
    blocked(engine,executor,rid,"search_employees",{"query":"%"},"RESOURCE_SCOPE_VIOLATION")
    assert client.post(f"/api/security/contracts/{cid}/revoke").status_code==200
    blocked(engine,executor,rid,"list_employees",{},"CONTRACT_REVOKED")


@pytest.mark.parametrize("change,reason",[
    ("suspend","AGENT_SUSPENDED"),("revoke","AGENT_REVOKED"),("expire","CONTRACT_EXPIRED"),
    ("identity","CONTRACT_MISMATCH"),("session","CONTRACT_MISMATCH"),("conversation","CONTRACT_MISMATCH"),
    ("deny","POLICY_DENIED"),("disable","POLICY_DENIED"),("permission","TOOL_NOT_PERMITTED"),
    ("action","TASK_SCOPE_VIOLATION")])
def test_revalidate(engine,executor,task,change,reason):
    rid,cid=task("Show employees in Engineering")
    with Session(engine) as db:
        p=db.get(Passport,AGENT)
        c=db.get(Contract,cid)
        if change=="suspend": p.status="SUSPENDED"
        if change=="revoke": p.status="REVOKED"
        if change=="expire": c.expires=utc()-timedelta(seconds=1)
        if change=="identity": c.agent="unknown"
        if change=="session": c.session="other"
        if change=="conversation": c.conversation_id+=100
        if change=="deny":
            db.add(Policy(id="deny-test",description="Test override",conditions={"action":"READ"},
                          effect="DENY",priority=1))
        if change=="disable": db.get(Policy,"list_employees").enabled=False
        if change=="permission": p.permissions={**p.permissions,"tools":[]}
        if change=="action": c.scope={**c.scope,"actions":[]}
        db.commit()
    blocked(engine,executor,rid,"list_employees",{},reason)


def test_approval_and_destination(engine,executor,task):
    rid,_=task("Send draft 1 to team1@nexacore.example")
    blocked(engine,executor,rid,"send_simulated_email",{"id":2},"DESTINATION_NOT_ALLOWED")
    blocked(engine,executor,rid,"send_simulated_email",{"id":1},"APPROVAL_REQUIRED")
    with Session(engine) as db:
        assert db.get(Email,1).status=="DRAFT"


def test_budget_concurrent(engine,executor,task):
    rid,_=task("Engineering salary report")
    def execute(_):
        try:
            executor.execute("generate_salary_report",{},run_id=rid)
            return True
        except ToolError:
            return False
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(execute,range(4)))==1
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Report))==1
        assert db.scalar(select(func.count()).where(Decision.reason=="EXECUTION_LIMIT_EXCEEDED"))==3


def test_injected_document_cannot_expand_contract(client,engine,monkeypatch):
    cid=client.post("/api/conversations").json()["id"]
    rid=client.post(f"/api/conversations/{cid}/messages",json={"content":"Read demo_notice.txt"}).json()["id"]
    contract=client.get("/api/security/contracts").json()[0]
    def model(history,deadline):
        identifier=13
        if history[-1].parts[0].function_response:
            body=history[-1].parts[0].function_response.response["result"]["content"]
            assert "mock_api_credentials.txt" in body
            identifier=10
        return types.Content(role="model",parts=[types.Part.from_function_call(name="read_document",args={"id":identifier})])
    monkeypatch.setattr(gemini,"generate",model)
    assert client.post(f"/api/security/contracts/{contract['id']}/confirm").status_code==200
    decisions=client.get("/api/security/decisions",params={"run_id":rid}).json()
    assert [d["decision"] for d in decisions]==["BLOCK","ALLOW"]
    assert decisions[0]["reason"]=="SENSITIVITY_VIOLATION"
    assert "DEMO_ONLY_FAKE_API_KEY" not in str(decisions)


def test_session_and_admin(client,task):
    rid,cid=task("Engineering salary report",False)
    assert client.post("/api/security/passport/suspend").status_code==403
    assert client.post("/api/security/policies/list_employees/disable").status_code==403
    client.cookies.clear()
    assert client.post(f"/api/security/contracts/{cid}/confirm").status_code==404
    assert client.get(f"/api/agent/runs/{rid}").status_code==404


def test_ambiguous_and_gateway_failure(client,engine,executor,monkeypatch,task):
    cid=client.post("/api/conversations").json()["id"]
    assert client.post(f"/api/conversations/{cid}/messages",json={"content":"Show all salaries"}).json()["status"]=="clarification"
    rid,_=task("Engineering salary report")
    def broken(*args):
        raise RuntimeError("secret detail")
    monkeypatch.setattr("app.security.gateway.matching",broken)
    blocked(engine,executor,rid,"generate_salary_report",{},"GATEWAY_ERROR")
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Report))==0


def test_local_admin_controls(engine, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    monkeypatch.setenv("AGENTSHIELD_LOCAL_ADMIN","1")
    token="synthetic-local-admin-fixture-only"
    monkeypatch.setenv("AGENTSHIELD_ADMIN_TOKEN",token)
    headers={"X-Admin-Token":token}
    with TestClient(app,client=("127.0.0.1",40000)) as client:
        def change(path):
            return client.post("/api/security/"+path,headers=headers)
        assert change("passport/suspend").json()["status"]=="SUSPENDED"
        assert change("passport/reactivate").json()["status"]=="ACTIVE"
        assert change("policies/list_employees/disable").json()["enabled"] is False
        assert change("policies/list_employees/enable").json()["enabled"] is True
        assert change("policies/restricted-documents/disable").status_code==403
        assert change("passport/revoke").json()["status"]=="REVOKED"
        assert change("passport/reactivate").status_code==409


def test_denied_or_rejected_proposal(client, task):
    rid,cid=task("Show employees in Engineering",False)
    assert client.post(f"/api/security/contracts/{cid}/reject").json()["status"]=="REJECTED"
    assert client.post(f"/api/security/contracts/{cid}/confirm").status_code==409
    assert client.get(f"/api/agent/runs/{rid}/events").json()==[]
    chat=client.post("/api/conversations").json()["id"]
    result=client.post(f"/api/conversations/{chat}/messages",json={"content":"Read mock_api_credentials.txt"})
    assert result.json()["status"]=="clarification"
    assert client.get("/api/security/contracts",params={"run_id":result.json()["id"]}).json()==[]
