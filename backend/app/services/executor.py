from time import monotonic

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.security import gateway
from app.models.monitor import Approval
from app.models.security import Contract
from . import approvals, audit

from app.models.company import Execution
from app.tools._handlers import Unavailable
from app.tools.registry import _REGISTRY


class ToolError(Exception):
    pass


class WaitingApproval(ToolError):
    pass


class ToolExecutor:
    def __init__(self, engine):
        self.engine = engine

    def execute(self, name, parameters, *, run_id=None, approval_id=None):
        started = monotonic()
        tool = _REGISTRY.get(name) if isinstance(name, str) else None
        with Session(self.engine) as db:
            def record(status, summary):
                db.add(Execution(tool_name=tool.info.name if tool else "unknown",
                                 input_summary="Values omitted", result_summary=summary,
                                 status=status, source=f"agent:{run_id}" if run_id else "internal",
                                 duration_ms=int((monotonic()-started)*1000)))

            try:
                db.execute(text("BEGIN IMMEDIATE"))
                db.info["approval_id"]=approval_id
                approval=db.get(Approval,approval_id) if approval_id else None
                if approval_id and (not approval or approval.status!="APPROVED"):
                    raise gateway.Violation("APPROVAL_REPLAY","Approval is unavailable or consumed")
                audit.emit(db,"TOOL_REQUESTED",run_id=run_id,tool=name if tool else "unknown",actor="agent")
                if tool is None:
                    raise gateway.Violation("UNKNOWN_TOOL","Unknown tool")
                args = tool.inputs.model_validate(parameters)
                matches = gateway.assess(db, tool, args, run_id)
                gateway.record(db,run_id,tool,"ALLOW","AUTHORIZED","Within confirmed scope",matches,started)
                audit.emit(db,"TOOL_STARTED",run_id=run_id,approval=approval,tool=name)
                result = tool.handler(db, args)
                db.flush()
                output = tool.outputs.validate_python(result)
                if hasattr(output, "content"):
                    output.content = output.content.replace("DEMO_ONLY_FAKE_API_KEY", "[redacted]")
                if approval:
                    approval.status="EXECUTED"
                    approval.executed=approvals.utc()
                audit.emit(db,"OUTPUT_PROTECTED",run_id=run_id,approval=approval,tool=name)
                audit.emit(db,"TOOL_SUCCEEDED",run_id=run_id,approval=approval,tool=name)
                record("SUCCEEDED", "Completed")
                db.commit()
                return output
            except gateway.Violation as exc:
                reason, code, policies = str(exc), exc.code, exc.policies
                if code=="APPROVAL_REQUIRED" and not approval_id:
                    decision=gateway.record(db,run_id,tool,"REQUIRE_APPROVAL",code,reason,policies,started)
                    approvals.pending(db,db.get(Contract,decision.contract_id),tool,args,decision)
                    record("WAITING",reason)
                    db.commit()
                    raise WaitingApproval(reason)
            except ValidationError:
                reason, code, policies = "Invalid data", "INVALID_ARGUMENTS", []
            except Unavailable:
                reason, code, policies = "Resource unavailable", "RESOURCE_SCOPE_VIOLATION", []
            except IntegrityError:
                reason, code, policies = "Resource conflict", "RESOURCE_CONFLICT", []
            except Exception:
                reason, code, policies = "Execution failed", "GATEWAY_ERROR", []
            db.rollback()
            db.execute(text("BEGIN IMMEDIATE"))
            audit.emit(db,"TOOL_REQUESTED",run_id=run_id,tool=name if tool else "unknown",actor="agent")
            gateway.record(db,run_id,tool,"REQUIRE_APPROVAL" if code=="APPROVAL_REQUIRED" else "BLOCK",
                           code, reason, policies, started)
            audit.emit(db,"TOOL_FAILED",run_id=run_id,tool=name if tool else "unknown",details={"code":code})
            record("FAILED", reason)
            db.commit()
            raise ToolError(reason)
