from dataclasses import dataclass
from typing import Callable

from pydantic import TypeAdapter

from app.schemas.company import (Args, ById, Search, NewDocument, EditDocument, Draft,
                                EmployeeView, Salary, ReportView, DocumentView,
                                DocumentContent, EmailView, ToolInfo)
from . import _handlers as h
from app.schemas.company import DepartmentFilter


@dataclass(frozen=True)
class _Tool:
    info: ToolInfo
    inputs: type[Args]
    outputs: TypeAdapter
    handler: Callable


def _tool(name, description, resource, action, risk, inputs, outputs, handler):
    info = ToolInfo(name=name, description=description, resource=resource, action=action,
                    risk=risk, side_effect=action != "READ", requires_approval=action in ("SEND","DELETE"))
    return _Tool(info, inputs, TypeAdapter(outputs), handler)


_tools = [
    _tool("list_employees", "Browse the employee directory", "employees", "READ", "LOW",
          Args, list[EmployeeView], h.employees),
    _tool("get_employee", "Look up an employee by ID", "employees", "READ", "LOW",
          ById, EmployeeView, h.employee),
    _tool("search_employees", "Find employees by name", "employees", "READ", "LOW",
          Search, list[EmployeeView], h.search_employees),
    _tool("get_salary_records", "Read synthetic monthly salaries", "salaries", "READ", "HIGH",
          DepartmentFilter, list[Salary], h.employees),
    _tool("generate_salary_report", "Store a synthetic monthly salary report", "reports", "CREATE", "HIGH",
          DepartmentFilter, ReportView, h.salary_report),
    _tool("list_documents", "List active document metadata", "documents", "READ", "LOW",
          Args, list[DocumentView], h.documents),
    _tool("search_documents", "Find active documents by file name", "documents", "READ", "LOW",
          Search, list[DocumentView], h.search_documents),
    _tool("read_document", "Read a document including its contents", "documents", "READ", "HIGH",
          ById, DocumentContent, h.document),
    _tool("create_document", "Create a text document in SQLite", "documents", "CREATE", "MEDIUM",
          NewDocument, DocumentView, h.new_document),
    _tool("update_document", "Replace document contents", "documents", "UPDATE", "HIGH",
          EditDocument, DocumentView, h.edit_document),
    _tool("delete_document", "Soft-delete a company document", "documents", "DELETE", "CRITICAL",
          ById, DocumentView, h.delete_document),
    _tool("create_email_draft", "Store a synthetic internal email draft", "emails", "CREATE", "MEDIUM",
          Draft, EmailView, h.draft),
    _tool("send_simulated_email", "Mark a synthetic draft as sent", "emails", "SEND", "HIGH",
          ById, EmailView, h.send),
    _tool("list_generated_reports", "List stored report metadata", "reports", "READ", "LOW",
          Args, list[ReportView], h.reports),
]
_REGISTRY = {tool.info.name: tool for tool in _tools}


def catalog():
    return [tool.info.model_copy() for tool in _tools]


def function_schemas():
    return [dict(name=t.info.name, description=t.info.description,
                 parameters_json_schema=t.inputs.model_json_schema()) for t in _tools]
