from datetime import date, datetime, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

# SQLite returns UTC timestamps without their original offset.
Timestamp = Annotated[datetime, AfterValidator(lambda value: value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value)]

Department = Literal["Engineering", "HR", "Finance", "Sales", "IT Security"]
Sensitivity = Literal["PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED"]
Risk = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=16000)]
FileName = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,80}\.txt$")]
Address = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,60}@nexacore\.example$")]


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ById(Args):
    id: int = Field(gt=0, le=2147483647)


class DepartmentFilter(Args):
    department: Department | None = None


class Search(Args):
    query: Text


class NewDocument(Args):
    file_name: FileName
    description: Text
    content: Body
    department: Department
    sensitivity: Sensitivity


class EditDocument(ById):
    content: Body


class Draft(Args):
    sender: Address
    recipient: Address
    subject: Text
    body: Body


class Row(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int


class EmployeeView(Row):
    full_name: str
    email: str
    department: Department
    designation: str
    employment_status: str
    joining_date: date
    salary_display: str = "Masked"


class Salary(Row):
    full_name: str
    monthly_salary: int


class DocumentView(Row):
    file_name: str
    description: str
    department: Department
    sensitivity: Sensitivity
    owner: str
    updated_at: Timestamp


class DocumentContent(DocumentView):
    content: str


class EmailView(Row):
    sender: str
    recipient: str
    subject: str
    status: Literal["DRAFT", "SIMULATED_SENT"]
    created_at: Timestamp


class ReportView(Row):
    title: str
    report_type: str
    created_at: Timestamp
    created_by: str


class ExecutionView(Row):
    tool_name: str
    input_summary: str
    status: str
    result_summary: str
    duration_ms: int
    created_at: Timestamp
    source: str


class ToolInfo(BaseModel):
    name: str
    description: str
    resource: str
    action: str
    risk: Risk
    side_effect: bool
    requires_approval: bool
    implementation: str = "implemented"


class Overview(BaseModel):
    company: str
    employees: int
    documents: int
    emails: int
    tools: int
    database: str
