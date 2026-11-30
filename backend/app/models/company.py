from datetime import date, datetime, timezone

from sqlalchemy import String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Employee(Base):
    __tablename__ = "employees"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=now)
    full_name: Mapped[str]
    email: Mapped[str] = mapped_column(String, unique=True)
    department: Mapped[str]
    designation: Mapped[str]
    monthly_salary: Mapped[int]
    employment_status: Mapped[str]
    joining_date: Mapped[date]


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=now)
    file_name: Mapped[str] = mapped_column(String, unique=True)
    description: Mapped[str]
    content: Mapped[str]
    department: Mapped[str]
    sensitivity: Mapped[str]
    owner: Mapped[str]
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)
    deleted: Mapped[bool] = mapped_column(default=False)


class Email(Base):
    __tablename__ = "emails"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=now)
    sender: Mapped[str]
    recipient: Mapped[str]
    subject: Mapped[str]
    body: Mapped[str]
    status: Mapped[str]


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=now)
    title: Mapped[str]
    report_type: Mapped[str]
    content: Mapped[str]
    created_by: Mapped[str]


class Execution(Base):
    __tablename__ = "executions"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=now)
    tool_name: Mapped[str]
    input_summary: Mapped[str]
    status: Mapped[str]
    result_summary: Mapped[str]
    duration_ms: Mapped[int]
    source: Mapped[str]
