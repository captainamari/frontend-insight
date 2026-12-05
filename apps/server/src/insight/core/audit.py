from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from insight.models.governance import AuditLog


async def record_audit(
    session: AsyncSession,
    *,
    actor_user_id: UUID | None,
    project_id: UUID | None,
    action: str,
    target_type: str,
    target_id: str | UUID | None = None,
    meta: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor_user_id,
        project_id=project_id,
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        meta=meta or {},
    )
    session.add(entry)
    return entry
