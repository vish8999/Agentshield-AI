from datetime import datetime
from sqlalchemy import JSON
from sqlalchemy.orm import Mapped, mapped_column
from .company import Base, now


class Passport(Base):
    __tablename__ = "agent_passports"
    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    role: Mapped[str]
    agent_type: Mapped[str]
    provider: Mapped[str]
    model: Mapped[str]
    permissions: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(default="ACTIVE")
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)


class Owner(Base):
    __tablename__ = "conversation_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    session: Mapped[str]


class Contract(Base):
    __tablename__ = "task_contracts"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(unique=True)
    conversation_id: Mapped[int]
    session: Mapped[str]
    agent: Mapped[str]
    request: Mapped[str]
    scope: Mapped[dict] = mapped_column(JSON)
    issued: Mapped[datetime] = mapped_column(default=now)
    expires: Mapped[datetime]
    status: Mapped[str] = mapped_column(default="PROPOSED")
    remaining: Mapped[int]
    permission_version: Mapped[int]
    policy_version: Mapped[int]
    version: Mapped[int] = mapped_column(default=1)


class Policy(Base):
    __tablename__ = "gateway_policies"
    id: Mapped[str] = mapped_column(primary_key=True)
    description: Mapped[str]
    conditions: Mapped[dict] = mapped_column(JSON)
    effect: Mapped[str]
    priority: Mapped[int]
    enabled: Mapped[bool] = mapped_column(default=True)
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)


class Decision(Base):
    __tablename__ = "security_decisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    agent: Mapped[str]
    contract_id: Mapped[int | None]
    run_id: Mapped[int | None] = mapped_column(index=True)
    tool: Mapped[str]
    arguments: Mapped[str] = mapped_column(default="Values omitted")
    decision: Mapped[str]
    risk: Mapped[str]
    reason: Mapped[str]
    explanation: Mapped[str]
    policies: Mapped[list] = mapped_column(JSON)
    timestamp: Mapped[datetime] = mapped_column(default=now)
    latency_ms: Mapped[float]
