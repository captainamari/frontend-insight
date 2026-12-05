from __future__ import annotations

from typing import cast
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from insight.core.audit import record_audit
from insight.core.deps import ProjectAccess
from insight.models.auth import User
from insight.models.governance import AuditLog
from insight.models.project import Module, Page, Project, ProjectMember
from insight.schemas.project import (
    CreateProjectRequest,
    EffectiveProjectRole,
    ProjectDetail,
    ProjectSummary,
    UpdateProjectRequest,
)


async def _fetch_project_counts(
    session: AsyncSession,
    project_ids: list[UUID],
) -> tuple[dict[UUID, int], dict[UUID, int], dict[UUID, int]]:
    if not project_ids:
        return {}, {}, {}

    mod_rows = (
        await session.execute(
            select(Module.project_id, func.count(Module.id))
            .where(Module.project_id.in_(project_ids))
            .group_by(Module.project_id)
        )
    ).all()
    page_rows = (
        await session.execute(
            select(Page.project_id, func.count(Page.id))
            .where(Page.project_id.in_(project_ids))
            .group_by(Page.project_id)
        )
    ).all()
    mem_rows = (
        await session.execute(
            select(ProjectMember.project_id, func.count(ProjectMember.user_id))
            .where(ProjectMember.project_id.in_(project_ids))
            .group_by(ProjectMember.project_id)
        )
    ).all()

    return (
        {pid: int(cnt) for pid, cnt in mod_rows},
        {pid: int(cnt) for pid, cnt in page_rows},
        {pid: int(cnt) for pid, cnt in mem_rows},
    )


def _build_project_summary(
    project: Project,
    *,
    effective_role: EffectiveProjectRole,
    can_manage: bool,
    can_read_diagnostics: bool,
    module_count: int,
    page_count: int,
    member_count: int,
) -> ProjectSummary:
    return ProjectSummary(
        id=project.id,
        app_id=project.app_id,
        name=project.name,
        timezone=project.timezone,
        is_active=project.is_active,
        created_at=project.created_at,
        my_role=effective_role,
        can_manage=can_manage,
        can_read_diagnostics=can_read_diagnostics,
        module_count=module_count,
        page_count=page_count,
        member_count=member_count,
        health_status="unknown",
    )


async def list_projects_for_user(
    session: AsyncSession,
    *,
    user: User,
    q: str | None,
    page: int,
    page_size: int,
    include_inactive: bool,
) -> tuple[list[ProjectSummary], int]:
    if user.global_role == "admin":
        base_stmt = select(Project)
        count_stmt = select(func.count(Project.id))
    else:
        base_stmt = select(Project).join(
            ProjectMember,
            (ProjectMember.project_id == Project.id) & (ProjectMember.user_id == user.id),
        )
        count_stmt = (
            select(func.count(Project.id))
            .select_from(Project)
            .join(
                ProjectMember,
                (ProjectMember.project_id == Project.id) & (ProjectMember.user_id == user.id),
            )
        )

    if not include_inactive:
        base_stmt = base_stmt.where(Project.is_active.is_(True))
        count_stmt = count_stmt.where(Project.is_active.is_(True))

    if q:
        pattern = f"%{q.strip()}%"
        cond = or_(Project.name.ilike(pattern), Project.app_id.ilike(pattern))
        base_stmt = base_stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = int((await session.execute(count_stmt)).scalar_one())
    projects = list(
        (
            await session.execute(
                base_stmt.order_by(Project.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )

    project_ids = [p.id for p in projects]
    mod_counts, page_counts, mem_counts = await _fetch_project_counts(session, project_ids)

    memberships: dict[UUID, ProjectMember] = {}
    if user.global_role != "admin" and project_ids:
        mem_rows = (
            await session.execute(
                select(ProjectMember).where(
                    ProjectMember.user_id == user.id,
                    ProjectMember.project_id.in_(project_ids),
                )
            )
        ).scalars()
        memberships = {m.project_id: m for m in mem_rows}

    items: list[ProjectSummary] = []
    for project in projects:
        if user.global_role == "admin":
            role: EffectiveProjectRole = "platform_admin"
            can_manage = True
            can_read_diag = True
        else:
            membership = memberships[project.id]
            role = cast(EffectiveProjectRole, membership.role)
            can_manage = membership.role in {"owner", "admin"}
            can_read_diag = bool(membership.can_read_diagnostics or can_manage)
        items.append(
            _build_project_summary(
                project,
                effective_role=role,
                can_manage=can_manage,
                can_read_diagnostics=can_read_diag,
                module_count=mod_counts.get(project.id, 0),
                page_count=page_counts.get(project.id, 0),
                member_count=mem_counts.get(project.id, 0),
            )
        )
    return items, total


async def get_project_detail(session: AsyncSession, *, access: ProjectAccess) -> ProjectDetail:
    project = access.project
    mod_counts, page_counts, mem_counts = await _fetch_project_counts(session, [project.id])
    return ProjectDetail(
        id=project.id,
        app_id=project.app_id,
        name=project.name,
        timezone=project.timezone,
        is_active=project.is_active,
        created_at=project.created_at,
        my_role=cast(EffectiveProjectRole, access.effective_role),
        can_manage=access.can_manage,
        can_read_diagnostics=access.can_read_diagnostics,
        module_count=mod_counts.get(project.id, 0),
        page_count=page_counts.get(project.id, 0),
        member_count=mem_counts.get(project.id, 0),
        health_status="unknown",
        allowed_origins=list(project.allowed_origins),
        raw_retention_days=project.raw_retention_days,
        diag_retention_days=project.diag_retention_days,
        diag_daily_quota_mb=project.diag_daily_quota_mb,
        health_thresholds=dict(project.health_thresholds),
    )


async def create_project(
    session: AsyncSession,
    *,
    actor: User,
    payload: CreateProjectRequest,
) -> ProjectDetail:
    existing = (
        await session.execute(select(Project).where(Project.app_id == payload.app_id))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A project with this app_id already exists",
        )

    project = Project(
        app_id=payload.app_id,
        name=payload.name.strip(),
        timezone=payload.timezone.strip(),
        allowed_origins=[origin.strip() for origin in payload.allowed_origins if origin.strip()],
        raw_retention_days=payload.raw_retention_days,
        diag_retention_days=payload.diag_retention_days,
        diag_daily_quota_mb=payload.diag_daily_quota_mb,
        health_thresholds=dict(payload.health_thresholds),
        is_active=True,
    )
    session.add(project)
    await session.flush()
    await record_audit(
        session,
        actor_user_id=actor.id,
        project_id=project.id,
        action="project.created",
        target_type="project",
        target_id=project.id,
        meta={"app_id": project.app_id, "name": project.name},
    )
    await session.commit()
    await session.refresh(project)
    access = ProjectAccess(
        project=project,
        user=actor,
        effective_role="platform_admin",
        can_manage=True,
        can_read_diagnostics=True,
    )
    return await get_project_detail(session, access=access)


async def update_project(
    session: AsyncSession,
    *,
    access: ProjectAccess,
    payload: UpdateProjectRequest,
) -> ProjectDetail:
    project = access.project
    changed: dict[str, object] = {}

    if payload.name is not None:
        project.name = payload.name.strip()
        changed["name"] = project.name
    if payload.timezone is not None:
        project.timezone = payload.timezone.strip()
        changed["timezone"] = project.timezone
    if payload.allowed_origins is not None:
        project.allowed_origins = [o.strip() for o in payload.allowed_origins if o.strip()]
        changed["allowed_origins_count"] = len(project.allowed_origins)
    if payload.raw_retention_days is not None:
        project.raw_retention_days = payload.raw_retention_days
        changed["raw_retention_days"] = project.raw_retention_days
    if payload.diag_retention_days is not None:
        project.diag_retention_days = payload.diag_retention_days
        changed["diag_retention_days"] = project.diag_retention_days
    if payload.diag_daily_quota_mb is not None:
        project.diag_daily_quota_mb = payload.diag_daily_quota_mb
        changed["diag_daily_quota_mb"] = project.diag_daily_quota_mb
    if payload.health_thresholds is not None:
        project.health_thresholds = dict(payload.health_thresholds)
        changed["health_thresholds_keys"] = sorted(project.health_thresholds.keys())
    if payload.is_active is not None:
        project.is_active = payload.is_active
        changed["is_active"] = project.is_active

    await record_audit(
        session,
        actor_user_id=access.user.id,
        project_id=project.id,
        action="project.updated",
        target_type="project",
        target_id=project.id,
        meta=changed,
    )
    await session.commit()
    await session.refresh(project)
    return await get_project_detail(session, access=access)


async def delete_project(
    session: AsyncSession,
    *,
    actor: User,
    project_id: UUID,
) -> None:
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    meta = {"app_id": project.app_id, "name": project.name}
    await record_audit(
        session,
        actor_user_id=actor.id,
        project_id=None,
        action="project.deleted",
        target_type="project",
        target_id=project.id,
        meta=meta,
    )
    await session.delete(project)
    await session.commit()


async def list_project_audit_logs(
    session: AsyncSession,
    *,
    project_id: UUID,
    limit: int,
) -> list[AuditLog]:
    stmt = (
        select(AuditLog)
        .where(AuditLog.project_id == project_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())
