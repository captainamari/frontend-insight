from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class LiveHealthResponse(BaseModel):
    status: Literal["ok"]


class ReadyHealthResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    database: Literal["ok", "error"]
    queue_depth: int
    queue_capacity: int
    accepting_writes: bool


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_user_id: UUID | None
    project_id: UUID | None
    action: str
    target_type: str
    target_id: str | None
    meta: dict[str, Any]
    created_at: datetime
