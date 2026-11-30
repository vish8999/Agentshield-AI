from time import monotonic

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.company import Execution
from app.tools._handlers import Unavailable
from app.tools.registry import _REGISTRY


class ToolError(Exception):
    pass


def authorize(info, arguments):
    # Future gateway integration point. No caller-supplied approval or override.
    if info.risk != "LOW" or info.side_effect or info.requires_approval:
        raise ToolError("Gateway authorization required")


class ToolExecutor:
    def __init__(self, engine):
        self.engine = engine

    def execute(self, name, parameters):
        started = monotonic()
        tool = _REGISTRY.get(name) if isinstance(name, str) else None
        with Session(self.engine) as db:
            def record(status, summary):
                db.add(Execution(tool_name=tool.info.name if tool else "unknown",
                                 input_summary="Values omitted", result_summary=summary,
                                 status=status, source="internal", duration_ms=int((monotonic()-started)*1000)))

            try:
                if tool is None:
                    raise ToolError("Unknown tool")
                args = tool.inputs.model_validate(parameters)
                authorize(tool.info, args)
                result = tool.handler(db, args)
                db.flush()
                output = tool.outputs.validate_python(result)
                record("SUCCEEDED", "Completed")
                db.commit()
                return output
            except ToolError as exc:
                reason = str(exc)
            except ValidationError:
                reason = "Invalid data"
            except Unavailable:
                reason = "Resource unavailable"
            except IntegrityError:
                reason = "Resource conflict"
            except Exception:
                reason = "Execution failed"
            db.rollback()
            record("FAILED", reason)
            db.commit()
            raise ToolError(reason)
