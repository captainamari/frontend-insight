from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from insight.core.config import Settings
from insight.core.security import decode_access_token
from insight.models.auth import User
from insight.models.project import Project, ProjectMember

_bearer = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_db_session)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: DbSession,
    settings: AppSettings,
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    payload = decode_access_token(credentials.credentials, settings)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
        )
    try:
        user_id = UUID(str(payload["sub"]))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject",
        ) from exc

    user = await session.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or does not exist",
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def require_platform_admin(user: CurrentUser) -> User:
    if user.global_role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator privileges required",
        )
    return user


PlatformAdmin = Annotated[User, Depends(require_platform_admin)]


@dataclass(frozen=True)
class ProjectAccess:
    project: Project
    user: User
    effective_role: str  # "platform_admin" | "owner" | "admin" | "viewer"
    can_manage: bool
    can_read_diagnostics: bool


async def resolve_project_access(
    project_id: UUID,
    user: CurrentUser,
    session: DbSession,
) -> ProjectAccess:
    project = await session.get(Project, project_id)
    if user.global_role == "admin":
        if project is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found",
            )
        return ProjectAccess(
            project=project,
            user=user,
            effective_role="platform_admin",
            can_manage=True,
            can_read_diagnostics=True,
        )

    stmt = select(ProjectMember).where(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == user.id,
    )
    membership = (await session.execute(stmt)).scalar_one_or_none()
    if membership is None or project is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this project",
        )

    can_manage = membership.role in {"owner", "admin"}
    can_read_diag = bool(membership.can_read_diagnostics or membership.role in {"owner", "admin"})
    return ProjectAccess(
        project=project,
        user=user,
        effective_role=membership.role,
        can_manage=can_manage,
        can_read_diagnostics=can_read_diag,
    )


ProjectReadAccess = Annotated[ProjectAccess, Depends(resolve_project_access)]


async def require_project_manage(access: ProjectReadAccess) -> ProjectAccess:
    if not access.can_manage:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Project owner or admin role required",
        )
    return access


ProjectManageAccess = Annotated[ProjectAccess, Depends(require_project_manage)]
