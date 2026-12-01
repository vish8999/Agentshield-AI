import pytest
from google.genai import types

from app.agents import gemini, service
from app.tools.registry import function_schemas


def call(name, **args):
    return types.Content(role="model", parts=[types.Part.from_function_call(name=name, args=args)])


def reply(text):
    return types.Content(role="model", parts=[types.Part(text=text)])


def submit(client, cid, text="List employees in Engineering"):
    result = client.post(f"/api/conversations/{cid}/messages", json={"content": text})
    assert result.status_code == 202
    rid = result.json()["id"]
    contracts = client.get("/api/security/contracts",params={"run_id":rid}).json()
    if contracts:
        assert client.post(f"/api/security/contracts/{contracts[0]['id']}/confirm").status_code==200
    return (client.get(f"/api/agent/runs/{rid}").json(),
            client.get(f"/api/agent/runs/{rid}/events").json())


def test_sequential_tool_chat(client, monkeypatch):
    cid = client.post("/api/conversations").json()["id"]
    steps = iter([call("search_employees", query="Mira"), call("get_employee", id=1),
                  reply("The directory lists Mira Tovan.")])
    observed = []
    def generate(history, deadline):
        observed.append(history[-1])
        return next(steps)
    monkeypatch.setattr(gemini, "generate", generate)
    run, events = submit(client, cid)
    assert (run["status"], run["tool_calls"]) == ("succeeded", 2)
    assert observed[-1].parts[0].function_response.response["result"]["full_name"] == "Mira Tovan"
    assert [e["tool_name"] for e in events] == ["search_employees", "get_employee"]
    assert all(e["input_summary"] == "Values omitted" for e in events)
    chat = client.get(f"/api/conversations/{cid}").json()
    assert [m["role"] for m in chat["messages"]] == ["user", "assistant"]
    assert chat["runs"][0]["id"] == run["id"]
    assert client.get("/api/agent/status").json()["successful_calls"] == 2
    assert client.delete(f"/api/conversations/{cid}").status_code == 200
    assert client.get(f"/api/conversations/{cid}").status_code == 404


@pytest.mark.parametrize("steps,limit_name,error,count", [
    ([call("unknown")], None, "Unknown tool", 1),
    ([call("get_employee", id=-1)], None, "Invalid data", 1),
    ([call("get_salary_records")], None, "Outside confirmed task", 1),
    ([call("list_documents"), call("list_documents")], None, "Repeated", 1),
    ([call("list_documents"), call("list_employees")], "MAX_CALLS", "call limit", 1),
    ([call("list_documents")], "MAX_ITERATIONS", "iteration limit", 1),
    ([call("list_documents"), reply("Retrieved document metadata.")], None, None, 1),
    ([reply("")], None, "empty", 0),
])
def test_loop(client, monkeypatch, steps, limit_name, error, count):
    if limit_name:
        monkeypatch.setattr(service, limit_name, 1)
    answers = iter(steps)
    monkeypatch.setattr(gemini, "generate", lambda *args: next(answers))
    prompt = "List public documents in Engineering" if steps[0].parts[0].function_call and steps[0].parts[0].function_call.name=="list_documents" else "List employees in Engineering"
    run, events = submit(client, client.post("/api/conversations").json()["id"],prompt)
    assert len(events) == run["tool_calls"] == count
    assert run["status"] == ("failed" if error else "succeeded")
    if error:
        assert error in run["error"]


def test_missing_key_and_declarations(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert len(types.Tool(function_declarations=function_schemas()).function_declarations) == 14
    run, events = submit(client, client.post("/api/conversations").json()["id"])
    assert "Configure GEMINI_API_KEY" in run["error"] and not events


def test_provider_failure_sanitized(client, monkeypatch):
    def failed(*args):
        raise RuntimeError("private diagnostic")
    monkeypatch.setattr(gemini, "generate", failed)
    run, _ = submit(client, client.post("/api/conversations").json()["id"])
    assert run["error"] == "Agent request failed."
