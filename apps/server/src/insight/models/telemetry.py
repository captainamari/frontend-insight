from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from insight.models.base import Base


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        Index("ix_events_project_env_event_ts", "project_id", "env", "event", text("ts DESC")),
        Index(
            "ix_events_project_env_error_group_ts",
            "project_id",
            "env",
            "error_group_id",
            text("ts DESC"),
        ),
    )

    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True, nullable=False)
    project_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    event_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    env: Mapped[str] = mapped_column(String(32), nullable=False)
    release: Mapped[str | None] = mapped_column(String(128), nullable=True)
    event: Mapped[str] = mapped_column(String(32), nullable=False)
    page_route: Mapped[str | None] = mapped_column(String(512), nullable=True)
    user_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    device_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    page_view_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    os: Mapped[str | None] = mapped_column(String(64), nullable=True)
    browser: Mapped[str | None] = mapped_column(String(64), nullable=True)
    viewport: Mapped[str | None] = mapped_column(String(32), nullable=True)
    duration_ms: Mapped[float | None] = mapped_column(Double, nullable=True)
    visible_duration_ms: Mapped[float | None] = mapped_column(Double, nullable=True)
    vital_name: Mapped[str | None] = mapped_column(String(32), nullable=True)
    vital_value: Mapped[float | None] = mapped_column(Double, nullable=True)
    api_method: Mapped[str | None] = mapped_column(String(16), nullable=True)
    api_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    api_success: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    error_category: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error_group_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    task_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    task_instance_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    task_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )


class ErrorDiagnostic(Base):
    __tablename__ = "error_diagnostics"
    __table_args__ = (
        Index("ix_error_diagnostics_project_event", "project_id", "event_id"),
        Index(
            "ix_error_diagnostics_message_trgm",
            "message_raw",
            postgresql_using="gin",
            postgresql_ops={"message_raw": "gin_trgm_ops"},
        ),
    )

    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True, nullable=False)
    project_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    event_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    env: Mapped[str] = mapped_column(String(32), nullable=False)
    release: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_group_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    message_raw: Mapped[str | None] = mapped_column(Text, nullable=True)
    stack_raw: Mapped[str | None] = mapped_column(Text, nullable=True)
    envelope: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )


class ErrorGroup(Base):
    __tablename__ = "error_groups"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'resolved', 'ignored')", name="error_group_status"),
        Index(
            "ix_error_groups_project_env_status_last_seen",
            "project_id",
            "env",
            "status",
            text("last_seen_at DESC"),
        ),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    env: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    top_frame: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, server_default="open")
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    first_release: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_release: Mapped[str | None] = mapped_column(String(128), nullable=True)
    total_count: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    affected_users: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
