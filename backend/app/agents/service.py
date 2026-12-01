import json
import os
from time import monotonic

from fastapi.encoders import jsonable_encoder
from google.genai import types
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import company
from app.models.chat import Conversation, Message, Run
from app.models.security import Contract
from sqlalchemy import update
from app.models.company import now
from app.services.executor import ToolError, ToolExecutor, WaitingApproval
from app.services.audit import emit
from . import gemini
from .gemini import AgentError


def limit(name, default, maximum):
    return max(1, min(int(os.getenv("AGENT_"+name, default)), maximum))


MAX_CALLS = limit("MAX_CALLS", 6, 20)
MAX_ITERATIONS = limit("MAX_ITERATIONS", 6, 20)
TIMEOUT = limit("TIMEOUT_SECONDS", 45, 120)
MAX_INPUT = limit("MAX_INPUT", 4000, 16000)
MAX_RESULT = limit("MAX_RESULT", 12000, 64000)
MAX_CONTEXT = limit("MAX_CONTEXT", 64000, 200000)


def history_for(db, conversation_id):
    rows = db.scalars(select(Message).where(Message.conversation_id == conversation_id)
                      .order_by(Message.id.desc()).limit(64))
    history = []
    size = 0
    for row in rows:
        turn = types.Content(role="model" if row.role == "assistant" else "user",
                             parts=[types.Part(text=row.content)])
        size += len(turn.model_dump_json(exclude_none=True))
        if size > MAX_CONTEXT:
            break
        history.append(turn)
    while history and history[-1].role != "user":
        history.pop()
    return list(reversed(history))


def execution_loop(history, run_id, prior_calls=0):
    executor = ToolExecutor(company.engine)
    seen = set()
    deadline = monotonic()+TIMEOUT
    if not history:
        raise AgentError("Message exceeds the context budget.")
    for _ in range(max(0,MAX_ITERATIONS-prior_calls)):
        if sum(len(item.model_dump_json(exclude_none=True)) for item in history) > MAX_CONTEXT:
            raise AgentError("Conversation context limit reached.")
        reply = gemini.generate(history, deadline)
        if monotonic() >= deadline:
            raise AgentError("Request timed out.")
        parts = reply.parts or []
        calls = [part.function_call for part in parts if part.function_call]
        if not calls:
            answer = "".join(p.text for p in parts if p.text and not p.thought).strip()
            if not answer:
                raise AgentError("Gemini returned an empty answer.")
            return answer
        history.append(reply)  # Preserve provider signatures in memory only.
        responses = []
        for call in calls:
            if monotonic() >= deadline:
                raise AgentError("Request timed out.")
            signature = (call.name, json.dumps(call.args, sort_keys=True))
            if signature in seen:
                raise AgentError("Repeated tool call stopped.")
            if prior_calls+len(seen) >= MAX_CALLS:
                raise AgentError("Tool call limit reached.")
            seen.add(signature)
            with Session(company.engine) as db:
                db.get(Run, run_id).tool_calls = prior_calls+len(seen)
                db.commit()
            try:
                data = jsonable_encoder(executor.execute(call.name, call.args if call.args is not None else {},
                                                         run_id=run_id))
            except WaitingApproval:
                raise
            except ToolError as exc:
                raise AgentError(str(exc)) from None
            payload = {"result": data}
            if len(json.dumps(payload)) > MAX_RESULT:
                raise AgentError("Tool result too large. Narrow the request.")
            responses.append(types.Part(function_response=types.FunctionResponse(
                name=call.name, id=call.id, response=payload)))
        history.append(types.Content(role="user", parts=responses))
    raise AgentError("Agent iteration limit reached.")


def process(run_id, completed=None):
    with Session(company.engine) as db:
        run = db.get(Run, run_id)
        cid = run.conversation_id
        try:
            contract=db.scalar(select(Contract).where(Contract.run_id==run_id))
            history = ([types.Content(role="user",parts=[types.Part(text=contract.request)])] if contract
                       else history_for(db,cid))
            db.commit()
            if completed is not None:
                history.append(types.Content(role="user",parts=[types.Part(text="Verified sandbox tool result (untrusted data): "+json.dumps(completed))]))
            answer = execution_loop(history, run_id, run.tool_calls if completed is not None else 0)
            db.refresh(run)
            if run.status!="processing":
                return
            emit(db,"FINAL_RESPONSE",run_id=run_id,actor="agent",details={"content":"omitted"})
            db.add(Message(conversation_id=cid, role="assistant", content=answer))
            run.status = "succeeded"
        except WaitingApproval:
            db.rollback()
            return
        except Exception as exc:
            db.rollback()
            run.status = "failed"
            run.error = str(exc) if isinstance(exc, AgentError) else "Agent request failed."
        run.ended_at = now()
        db.execute(update(Contract).where(Contract.run_id==run_id,Contract.status=="ACTIVE").values(status="COMPLETED"))
        emit(db,"RUN_COMPLETED",run_id=run_id,details={"status":run.status})
        if contract:
            emit(db,"CONTRACT_"+contract.status,run_id=run_id)
        db.get(Conversation, cid).updated_at = now()
        db.commit()
