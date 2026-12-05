from __future__ import annotations

from typing import cast
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from insight.core.audit import record_audit
from insight.core.deps import ProjectAccess
from insight.models.auth import User
from insight.models.project import ProjectMember
from insight.schemas.auth import GlobalRole
from insight.schemas.project import (
    AddProjectMemberRequest,
    ProjectMemberResponse,
    ProjectRole,
    UpdateProjectMemberRequest,
)


def _to_member_response(member: ProjectMember, user: User) -> ProjectMemberResponse:
    return ProjectMemberResponse(
        project_id=member.project_id,
        user_id=member.user_id,
        email=user.email,
        display_name=user.display_name,
        global_role=cast(GlobalRole, user.global_role),
        is_active=user.is_active,
        role=cast(ProjectRole, member.role),
        can_read_diagnostics=member.can_read_diagnostics,
        created_at=member.created_at,
    )


async def list_project_members(
    session: AsyncSession,
    *,
    project_id: UUID,
) -> list[ProjectMemberResponse]:
    stmt = (
        select(ProjectMember, User)
        .join(User, User.id == ProjectMember.user_id)
        .where(ProjectMember.project_id == project_id)
        .order_by(ProjectMember.created_at.asc())
    )
    rows = (await session.execute(stmt)).all()
    return [_to_member_response(member, user) for member, user in rows]


async def add_project_member(
    session: AsyncSession,
    *,
    access: ProjectAccess,
    payload: AddProjectMemberRequest,
) -> ProjectMemberResponse:
    if payload.user_id is not None:
        target_user = await session.get(User, payload.user_id)
    else:
        email = str(payload.email).strip().lower()
        target_user = (
            await session.execute(select(User).where(User.email == email))
        ).scalar_one_or_none()

    if target_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if access.effective_role == "admin" and payload.role == "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Project admin cannot grant owner role",
        )

    existing = (
        await session.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == access.project.id,
                ProjectMember.user_id == target_user.id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this project",
        )

    member = ProjectMember(
        project_id=access.project.id,
        user_id=target_user.id,
        role=payload.role,
        can_read_diagnostics=payload.can_read_diagnostics,
    )
    session.add(member)
    await session.flush()
    await record_audit(
        session,
        actor_user_id=access.user.id,
        project_id=access.project.id,
        action="member.added",
        target_type="project_member",
        target_id=target_user.id,
        meta={
            "email": target_user.email,
            "role": member.role,
            "can_read_diagnostics": member.can_read_diagnostics,
        },
    )
    await session.commit()
    await session.refresh(member)
    return _to_member_response(member, target_user)


async def update_project_member(
    session: AsyncSession,
    *,
    access: ProjectAccess,
    user_id: UUID,
    payload: UpdateProjectMemberRequest,
) -> ProjectMemberResponse:
    member = (
        await session.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == access.project.id,
                ProjectMember.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project member not found",
        )

    if access.effective_role == "admin" and (member.role == "owner" or payload.role == "owner"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Project admin cannot modify or grant owner role",
        )

    changed: dict[str, object] = {}
    if payload.role is not None:
        member.role = payload.role
        changed["role"] = member.role
    if payload.can_read_diagnostics is not None:
        member.can_read_diagnostics = payload.can_read_diagnostics
        changed["can_read_diagnostics"] = member.can_read_diagnostics

    await record_audit(
        session,
        actor_user_id=access.user.id,
        project_id=access.project.id,
        action="member.updated",
        target_type="project_member",
        target_id=user_id,
        meta=changed,
    )
    await session.commit()
    await session.refresh(member)
    target_user = await session.get(User, user_id)
    assert target_user is not None
    return _to_member_response(member, target_user)


async def remove_project_member(
    session: AsyncSession,
    *,
    access: ProjectAccess,
    user_id: UUID,
) -> None:
    member = (
        await session.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == access.project.id,
                ProjectMember.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project member not found",
        )

    if access.effective_role == "admin" and member.role == "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Project admin cannot remove a project owner",
        )

    await record_audit(
        session,
        actor_user_id=access.user.id,
        project_id=access.project.id,
        action="member.removed",
        target_type="project_member",
        target_id=user_id,
        meta={"previous_role": member.role},
    )
    await session.delete(member)
    await session.commit()
