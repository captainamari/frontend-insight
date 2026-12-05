from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from insight.core.audit import record_audit
from insight.core.deps import ProjectAccess
from insight.models.project import Module, Page
from insight.schemas.project import (
    CreateModuleRequest,
    CreatePageRequest,
    PageResponse,
    UpdateModuleRequest,
    UpdatePageRequest,
)


async def list_modules(session: AsyncSession, *, project_id: UUID) -> list[Module]:
    stmt = (
        select(Module)
        .where(Module.project_id == project_id)
        .order_by(Module.display_order.asc(), Module.name.asc())
    )
    return list((await session.execute(stmt)).scalars().all())


async def create_module(
    session: AsyncSession,
    *,
    access: ProjectAccess,
    payload: CreateModuleRequest,
) -> Module:
    existing = (
        await session.execute(
            select(Module).where(
                Module.project_id == access.project.id,
                Module.module_key == payload.module_key,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A module with this module_key already exists in the project",
        )

    module = Module(
        project_id=access.project.id,
        module_key=payload.module_key,
        name=payload.name.strip(),
        display_order=payload.display_order,
        is_active=payload.is_active,
    )
    session.add(module)
    await session.flush()
    await record_audit(
        session,
        actor_user_id=access.user.id,
        project_id=access.project.id,
        action="module.created",
        target_type="module",
        target_id=module.id,
        meta={"module_key": module.module_key, "name": module.name},
    )
    await session.commit()
    await session.refresh(module)
    return module


async def update_module(
    session: AsyncSession,
    *,
    access: ProjectAccess,
    module_id: UUID,
    payload: UpdateModuleRequest,
) -> Module:
    module = (
        await session.execute(
            select(Module).where(Module.id == module_id, Module.project_id == access.project.id)
        )
    ).scalar_one_or_none()
    if module is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Module not found")

    changed: dict[str, object] = {}
    if payload.module_key is not None and payload.module_key != module.module_key:
        conflict = (
            await session.execute(
                select(Module).where(
                    Module.project_id == access.project.id,
                    Module.module_key == payload.module_key,
                    Module.id != module.id,
                )
            )
        ).scalar_one_or_none()
        if conflict is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A module with this module_key already exists in the project",
            )
        module.module_key = payload.module_key
        changed["module_key"] = module.module_key

    if payload.name is not None:
        module.name = payload.name.strip()
        changed["name"] = module.name
    if payload.display_order is not None:
        module.display_order = payload.display_order
        changed["display_order"] = module.display_order
    if payload.is_active is not None:
        module.is_active = payload.is_active
        changed["is_active"] = module.is_active

    await record_audit(
        session,
        actor_user_id=access.user.id,
        project_id=access.project.id,
        action="module.updated",
        target_type="module",
        target_id=module.id,
        meta=changed,
    )
    await session.commit()
    await session.refresh(module)
    return module


async def delete_module(
    session: AsyncSession,
    *,
    access: ProjectAccess,
    module_id: UUID,
) -> None:
    module = (
        await session.execute(
            select(Module).where(Module.id == module_id, Module.project_id == access.project.id)
        )
    ).scalar_one_or_none()
    if module is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Module not found")

    await record_audit(
        session,
        actor_user_id=access.user.id,
        project_id=access.project.id,
        action="module.deleted",
        target_type="module",
        target_id=module.id,
        meta={"module_key": module.module_key},
    )
    await session.delete(module)
    await session.commit()


async def _validate_module_belongs_to_project(
    session: AsyncSession,
    *,
    project_id: UUID,
    module_id: UUID | None,
) -> Module | None:
    if module_id is None:
        return None
    module = (
        await session.execute(
            select(Module).where(Module.id == module_id, Module.project_id == project_id)
        )
    ).scalar_one_or_none()
    if module is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="module_id does not belong to this project",
        )
    return module


async def list_pages(
    session: AsyncSession,
    *,
    project_id: UUID,
    module_id: UUID | None = None,
) -> list[PageResponse]:
    stmt = (
        select(Page, Module.name)
        .outerjoin(Module, Module.id == Page.module_id)
        .where(Page.project_id == project_id)
        .order_by(Page.is_core.desc(), Page.page_route.asc())
    )
    if module_id is not None:
        stmt = stmt.where(Page.module_id == module_id)
    rows = (await session.execute(stmt)).all()
    return [
        PageResponse(
            id=page.id,
            project_id=page.project_id,
            module_id=page.module_id,
            module_name=module_name,
            page_route=page.page_route,
            name=page.name,
            is_core=page.is_core,
            is_active=page.is_active,
        )
        for page, module_name in rows
    ]


async def create_page(
    session: AsyncSession,
    *,
    access: ProjectAccess,
    payload: CreatePageRequest,
) -> PageResponse:
    existing = (
        await session.execute(
            select(Page).where(
                Page.project_id == access.project.id,
                Page.page_route == payload.page_route,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A page with this page_route already exists in the project",
        )

    module = await _validate_module_belongs_to_project(
        session,
        project_id=access.project.id,
        module_id=payload.module_id,
    )

    page = Page(
        project_id=access.project.id,
        module_id=payload.module_id,
        page_route=payload.page_route,
        name=payload.name.strip(),
        is_core=payload.is_core,
        is_active=payload.is_active,
    )
    session.add(page)
    await session.flush()
    await record_audit(
        session,
        actor_user_id=access.user.id,
        project_id=access.project.id,
        action="page.created",
        target_type="page",
        target_id=page.id,
        meta={"page_route": page.page_route, "name": page.name},
    )
    await session.commit()
    await session.refresh(page)
    return PageResponse(
        id=page.id,
        project_id=page.project_id,
        module_id=page.module_id,
        module_name=module.name if module else None,
        page_route=page.page_route,
        name=page.name,
        is_core=page.is_core,
        is_active=page.is_active,
    )


async def update_page(
    session: AsyncSession,
    *,
    access: ProjectAccess,
    page_id: UUID,
    payload: UpdatePageRequest,
) -> PageResponse:
    page = (
        await session.execute(
            select(Page).where(Page.id == page_id, Page.project_id == access.project.id)
        )
    ).scalar_one_or_none()
    if page is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Page not found")

    changed: dict[str, object] = {}
    if payload.page_route is not None and payload.page_route != page.page_route:
        conflict = (
            await session.execute(
                select(Page).where(
                    Page.project_id == access.project.id,
                    Page.page_route == payload.page_route,
                    Page.id != page.id,
                )
            )
        ).scalar_one_or_none()
        if conflict is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A page with this page_route already exists in the project",
            )
        page.page_route = payload.page_route
        changed["page_route"] = page.page_route

    if payload.name is not None:
        page.name = payload.name.strip()
        changed["name"] = page.name

    module_name: str | None = None
    if payload.clear_module:
        page.module_id = None
        changed["module_id"] = None
    elif payload.module_id is not None:
        module = await _validate_module_belongs_to_project(
            session,
            project_id=access.project.id,
            module_id=payload.module_id,
        )
        page.module_id = payload.module_id
        module_name = module.name if module else None
        changed["module_id"] = str(payload.module_id)
    elif page.module_id is not None:
        existing_mod = await session.get(Module, page.module_id)
        module_name = existing_mod.name if existing_mod else None

    if payload.is_core is not None:
        page.is_core = payload.is_core
        changed["is_core"] = page.is_core
    if payload.is_active is not None:
        page.is_active = payload.is_active
        changed["is_active"] = page.is_active

    await record_audit(
        session,
        actor_user_id=access.user.id,
        project_id=access.project.id,
        action="page.updated",
        target_type="page",
        target_id=page.id,
        meta=changed,
    )
    await session.commit()
    await session.refresh(page)
    return PageResponse(
        id=page.id,
        project_id=page.project_id,
        module_id=page.module_id,
        module_name=module_name,
        page_route=page.page_route,
        name=page.name,
        is_core=page.is_core,
        is_active=page.is_active,
    )


async def delete_page(
    session: AsyncSession,
    *,
    access: ProjectAccess,
    page_id: UUID,
) -> None:
    page = (
        await session.execute(
            select(Page).where(Page.id == page_id, Page.project_id == access.project.id)
        )
    ).scalar_one_or_none()
    if page is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Page not found")

    await record_audit(
        session,
        actor_user_id=access.user.id,
        project_id=access.project.id,
        action="page.deleted",
        target_type="page",
        target_id=page.id,
        meta={"page_route": page.page_route},
    )
    await session.delete(page)
    await session.commit()
