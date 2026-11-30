from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.company import session
from app.models.company import Document, Email, Employee, Execution, Report
from app.schemas.company import (DocumentView, EmailView, EmployeeView, ExecutionView,
                                Overview, ReportView, ToolInfo)
from app.tools.registry import catalog

router = APIRouter(prefix="/api")


@router.get("/company/overview")
def overview(db: Session = Depends(session)) -> Overview:
    def count(model, *conditions):
        return db.scalar(select(func.count()).select_from(model).where(*conditions))
    return Overview(company="NexaCore Technologies", employees=count(Employee),
                    documents=count(Document, Document.deleted.is_(False)), emails=count(Email),
                    tools=len(catalog()), database="connected")


@router.get("/company/employees")
def employees(db: Session = Depends(session)) -> list[EmployeeView]:
    return db.scalars(select(Employee).order_by(Employee.id)).all()


@router.get("/company/employees/{employee_id}")
def employee(employee_id: int = Path(gt=0, le=2147483647), db: Session = Depends(session)) -> EmployeeView:
    record = db.get(Employee, employee_id)
    if record is None:
        raise HTTPException(404, "Employee unavailable")
    return record


@router.get("/company/documents")
def documents(db: Session = Depends(session)) -> list[DocumentView]:
    return db.scalars(select(Document).where(Document.deleted.is_(False)).order_by(Document.id)).all()


@router.get("/company/emails")
def emails(db: Session = Depends(session)) -> list[EmailView]:
    return db.scalars(select(Email).order_by(Email.id)).all()


@router.get("/company/reports")
def reports(db: Session = Depends(session)) -> list[ReportView]:
    return db.scalars(select(Report).order_by(Report.id.desc())).all()


@router.get("/tools")
def tools() -> list[ToolInfo]:
    return catalog()


@router.get("/tools/executions")
def executions(db: Session = Depends(session)) -> list[ExecutionView]:
    return db.scalars(select(Execution).order_by(Execution.id.desc()).limit(100)).all()


@router.get("/tools/{tool_name}")
def tool(tool_name: str) -> ToolInfo:
    for info in catalog():
        if info.name == tool_name:
            return info
    raise HTTPException(404, "Unknown tool")
