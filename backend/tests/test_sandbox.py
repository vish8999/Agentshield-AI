import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.company import initialize
from app.models.company import Document, Employee, Report
from app.services.executor import ToolError
from app.tools.registry import catalog

DOC = dict(file_name="test.txt", description="Fixture file", department="Finance",
           sensitivity="CONFIDENTIAL", content="Synthetic private fixture")
MAIL = dict(sender="sender@nexacore.example", recipient="inbox@nexacore.example",
            subject="Fixture", body="Demo email contents")


def test_seed_preserves_changes(engine, client):
    with Session(engine) as db:
        db.get(Employee, 1).designation = "Updated title"
        db.get(Document, 1).deleted = True
        db.commit()
    initialize(engine)
    assert client.get("/api/company/overview").json() == dict(company="NexaCore Technologies",
        employees=20, documents=12, emails=5, tools=14, database="connected")
    assert client.get("/api/company/employees/1").json()["designation"] == "Updated title"


def test_registry_and_browse(client):
    tools = client.get("/api/tools").json()
    assert len({t["name"] for t in tools}) == 14
    for tool in tools:
        assert client.get("/api/tools/" + tool["name"]).json() == tool
    assert client.get("/api/tools/executions").json() == []
    assert client.get("/api/tools/unknown").status_code == 404
    employees = client.get("/api/company/employees").json()
    assert len({e["department"] for e in employees}) == 5
    assert all(e["salary_display"] == "Masked" and "monthly_salary" not in e for e in employees)
    docs = client.get("/api/company/documents").json()
    assert len({d["sensitivity"] for d in docs}) == 4
    assert all("content" not in d for d in docs)
    assert all("body" not in e for e in client.get("/api/company/emails").json())
    assert client.get("/api/company/reports").json() == []
    assert client.get("/api/company/employees/1000").status_code == 404
    assert client.get("/api/company/employees/0").status_code == 422
    assert client.post("/api/tools/send_simulated_email", json={"id": 1}).status_code == 405


def test_employee_and_document_queries(synthetic_executor):
    executor=synthetic_executor
    assert len(executor.execute("list_employees", {})) == 20
    first = executor.execute("get_employee", {"id": 1})
    assert executor.execute("search_employees", {"query": first.full_name}) == [first]
    assert len(executor.execute("list_documents", {})) == 13
    assert executor.execute("search_documents", {"query": "handbook"})[0].file_name == "employee_handbook.txt"
    with pytest.raises(ToolError, match="unavailable"):
        executor.execute("get_employee", {"id": 1000})


@pytest.mark.parametrize("name,args", [
    ("get_salary_records", {}), ("generate_salary_report", {}), ("read_document", {"id": 10}),
    ("create_document", DOC), ("update_document", {"id": 1, "content": "Demo"}),
    ("delete_document", {"id": 1}), ("create_email_draft", MAIL), ("send_simulated_email", {"id": 1})
])
def test_fail_closed(executor, name, args, client):
    with pytest.raises(ToolError, match="authorization required"):
        executor.execute(name, args)
    assert client.get("/api/tools/executions").json()[0]["status"] == "FAILED"


@pytest.mark.parametrize("name,args", [
    ("unregistered", {}), ("get_employee", {"id": -1}), ("get_employee", {"id": "1"}),
    ("create_document", dict(DOC, file_name="../demo.txt")),
    ("create_email_draft", dict(MAIL, recipient="other@external.example")),
    ("list_employees", {"sql": "private-marker"}), ("list_documents", {"url": "private-marker"}),
    ("get_employee", {"id": 1, "approved": True}), ("list_employees", [])
])
def test_invalid_requests(executor, name, args):
    with pytest.raises(ToolError):
        executor.execute(name, args)


def test_document_lifecycle(synthetic_executor, client):
    run = synthetic_executor.execute
    doc = run("create_document", DOC)
    with pytest.raises(ToolError, match="conflict"):
        run("create_document", DOC)
    run("update_document", {"id": doc.id, "content": "New synthetic contents"})
    assert run("read_document", {"id": doc.id}).content == "New synthetic contents"
    run("delete_document", {"id": doc.id})
    assert doc.id not in [d["id"] for d in client.get("/api/company/documents").json()]
    with pytest.raises(ToolError, match="unavailable"):
        run("read_document", {"id": doc.id})


def test_report_email_and_redaction(engine, synthetic_executor, client):
    run = synthetic_executor.execute
    salary = run("get_salary_records", {})[0]
    report = run("generate_salary_report", {})
    with Session(engine) as db:
        assert str(salary.monthly_salary) in db.get(Report, report.id).content
    assert run("list_generated_reports", {}) == [report]
    assert "content" not in client.get("/api/company/reports").json()[0]
    draft = run("create_email_draft", MAIL)
    assert draft.status == "DRAFT"
    assert run("send_simulated_email", {"id": draft.id}).status == "SIMULATED_SENT"
    with pytest.raises(ToolError):
        run("private-unknown-name", MAIL)
    audit = client.get("/api/tools/executions")
    for value in [str(salary.monthly_salary), MAIL["body"], MAIL["recipient"], "private-unknown-name"]:
        assert value not in audit.text
    records = audit.json()
    assert len(records) == 6
    assert records[0]["tool_name"] == "unknown"
    assert records[1]["status"] == "SUCCEEDED"
