from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from insight.core.deps import (
    CurrentUser,
    DbSession,
    PlatformAdmin,
    ProjectManageAccess,
    ProjectReadAccess,
)
from insight.modules.projects import member_service, service, structure_service
from insight.schemas.common import AuditLogResponse
from insight.schemas.project import (
    AddProjectMemberRequest,
    CreateModuleRequest,
    CreatePageRequest,
    CreateProjectRequest,
    ModuleResponse,
    PageResponse,
    ProjectDetail,
    ProjectListResponse,
    ProjectMemberResponse,
    UpdateModuleRequest,
    UpdatePageRequest,
    UpdateProjectMemberRequest,
    UpdateProjectRequest,
)

projects_router = APIRouter(prefix="/api/v1/projects", tags=["projects"])


@projects_router.get("", response_model=ProjectListResponse)
async def list_projects(
    current_user: CurrentUser,
    session: DbSession,
    q: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    include_inactive: bool = Query(default=False),
) -> ProjectListResponse:
    items, total = await service.list_projects_for_user(
        session,
        user=current_user,
        q=q,
        page=page,
        page_size=page_size,
        include_inactive=include_inactive,
    )
    return ProjectListResponse(items=items, total=total, page=page, page_size=page_size)


@projects_router.post("", response_model=ProjectDetail, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: CreateProjectRequest,
    admin: PlatformAdmin,
    session: DbSession,
) -> ProjectDetail:
    return await service.create_project(session, actor=admin, payload=payload)


@projects_router.get("/{project_id}", response_model=ProjectDetail)
async def get_project(
    access: ProjectReadAccess,
    session: DbSession,
) -> ProjectDetail:
    return await service.get_project_detail(session, access=access)


@projects_router.patch("/{project_id}", response_model=ProjectDetail)
async def update_project(
    payload: UpdateProjectRequest,
    access: ProjectManageAccess,
    session: DbSession,
) -> ProjectDetail:
    return await service.update_project(session, access=access, payload=payload)


@projects_router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: UUID,
    admin: PlatformAdmin,
    session: DbSession,
) -> Response:
    await service.delete_project(session, actor=admin, project_id=project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@projects_router.get("/{project_id}/modules", response_model=list[ModuleResponse])
async def list_modules(
    access: ProjectReadAccess,
    session: DbSession,
) -> list[ModuleResponse]:
    modules = await structure_service.list_modules(session, project_id=access.project.id)
    return [ModuleResponse.model_validate(item) for item in modules]


@projects_router.post(
    "/{project_id}/modules",
    response_model=ModuleResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_module(
    payload: CreateModuleRequest,
    access: ProjectManageAccess,
    session: DbSession,
) -> ModuleResponse:
    created = await structure_service.create_module(session, access=access, payload=payload)
    return ModuleResponse.model_validate(created)


@projects_router.patch("/{project_id}/modules/{module_id}", response_model=ModuleResponse)
async def update_module(
    module_id: UUID,
    payload: UpdateModuleRequest,
    access: ProjectManageAccess,
    session: DbSession,
) -> ModuleResponse:
    updated = await structure_service.update_module(
        session,
        access=access,
        module_id=module_id,
        payload=payload,
    )
    return ModuleResponse.model_validate(updated)


@projects_router.delete(
    "/{project_id}/modules/{module_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_module(
    module_id: UUID,
    access: ProjectManageAccess,
    session: DbSession,
) -> Response:
    await structure_service.delete_module(session, access=access, module_id=module_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@projects_router.get("/{project_id}/pages", response_model=list[PageResponse])
async def list_pages(
    access: ProjectReadAccess,
    session: DbSession,
    module_id: UUID | None = Query(default=None),
) -> list[PageResponse]:
    return await structure_service.list_pages(
        session,
        project_id=access.project.id,
        module_id=module_id,
    )


@projects_router.post(
    "/{project_id}/pages",
    response_model=PageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_page(
    payload: CreatePageRequest,
    access: ProjectManageAccess,
    session: DbSession,
) -> PageResponse:
    return await structure_service.create_page(session, access=access, payload=payload)


@projects_router.patch("/{project_id}/pages/{page_id}", response_model=PageResponse)
async def update_page(
    page_id: UUID,
    payload: UpdatePageRequest,
    access: ProjectManageAccess,
    session: DbSession,
) -> PageResponse:
    return await structure_service.update_page(
        session,
        access=access,
        page_id=page_id,
        payload=payload,
    )


@projects_router.delete(
    "/{project_id}/pages/{page_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_page(
    page_id: UUID,
    access: ProjectManageAccess,
    session: DbSession,
) -> Response:
    await structure_service.delete_page(session, access=access, page_id=page_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@projects_router.get("/{project_id}/members", response_model=list[ProjectMemberResponse])
async def list_members(
    access: ProjectReadAccess,
    session: DbSession,
) -> list[ProjectMemberResponse]:
    return await member_service.list_project_members(session, project_id=access.project.id)


@projects_router.post(
    "/{project_id}/members",
    response_model=ProjectMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_member(
    payload: AddProjectMemberRequest,
    access: ProjectManageAccess,
    session: DbSession,
) -> ProjectMemberResponse:
    return await member_service.add_project_member(session, access=access, payload=payload)


@projects_router.patch("/{project_id}/members/{user_id}", response_model=ProjectMemberResponse)
async def update_member(
    user_id: UUID,
    payload: UpdateProjectMemberRequest,
    access: ProjectManageAccess,
    session: DbSession,
) -> ProjectMemberResponse:
    return await member_service.update_project_member(
        session,
        access=access,
        user_id=user_id,
        payload=payload,
    )


@projects_router.delete(
    "/{project_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_member(
    user_id: UUID,
    access: ProjectManageAccess,
    session: DbSession,
) -> Response:
    await member_service.remove_project_member(session, access=access, user_id=user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@projects_router.get("/{project_id}/audit-logs", response_model=list[AuditLogResponse])
async def list_audit_logs(
    access: ProjectManageAccess,
    session: DbSession,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[AuditLogResponse]:
    logs = await service.list_project_audit_logs(
        session,
        project_id=access.project.id,
        limit=limit,
    )
    return [AuditLogResponse.model_validate(item) for item in logs]
