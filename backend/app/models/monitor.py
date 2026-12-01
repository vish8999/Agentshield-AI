from datetime import datetime
from sqlalchemy import JSON
from sqlalchemy.orm import Mapped, mapped_column
from .company import Base, now


class Approval(Base):
    __tablename__ = "approval_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(index=True)
    contract_id: Mapped[int]
    conversation_id: Mapped[int]
    agent: Mapped[str]
    session: Mapped[str]
    decision_id: Mapped[int]
    tool: Mapped[str]
    payload: Mapped[dict] = mapped_column(JSON)
    display: Mapped[dict] = mapped_column(JSON)
    fingerprint: Mapped[str] = mapped_column(unique=True)
    created: Mapped[datetime] = mapped_column(default=now)
    expires: Mapped[datetime]
    status: Mapped[str] = mapped_column(index=True)
    reviewer: Mapped[str | None]
    comment: Mapped[str | None]
    reviewed: Mapped[datetime | None]
    executed: Mapped[datetime | None]


class Audit(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    event: Mapped[str] = mapped_column(index=True)
    run_id: Mapped[int | None] = mapped_column(index=True)
    conversation_id: Mapped[int | None]
    contract_id: Mapped[int | None]
    approval_id: Mapped[int | None]
    decision_id: Mapped[int | None]
    actor: Mapped[str]
    agent: Mapped[str]
    tool: Mapped[str | None]
    severity: Mapped[str]
    decision: Mapped[str | None]
    reason: Mapped[str | None]
    details: Mapped[dict] = mapped_column(JSON)
    timestamp: Mapped[str]
    correlation: Mapped[str]
    previous: Mapped[str]
    digest: Mapped[str]


class Alert(Base):
    __tablename__ = "security_alerts"
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int]
    contract_id: Mapped[int | None]
    title: Mapped[str]
    severity: Mapped[str]
    agent: Mapped[str]
    created: Mapped[datetime] = mapped_column(default=now)
    acknowledged: Mapped[bool] = mapped_column(default=False)
