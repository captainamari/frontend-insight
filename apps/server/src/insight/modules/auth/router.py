from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response, status

from insight.core.deps import AppSettings, CurrentUser, DbSession, PlatformAdmin
from insight.core.responses import FastOrjsonResponse
from insight.core.security import clear_refresh_cookie, set_refresh_cookie
from insight.modules.auth import service
from insight.schemas.auth import (
    CreateUserRequest,
    LoginRequest,
    ResetPasswordRequest,
    TokenResponse,
    UpdateUserRequest,
    UserListResponse,
    UserResponse,
)

auth_router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
users_router = APIRouter(prefix="/api/v1/users", tags=["users"])


@auth_router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    response: Response,
    session: DbSession,
    settings: AppSettings,
) -> TokenResponse:
    bundle = await service.authenticate_user(
        session,
        email=str(payload.email),
        password=payload.password,
        settings=settings,
    )
    set_refresh_cookie(response, bundle.refresh_token, settings)
    return TokenResponse(
        access_token=bundle.access_token,
        expires_in=bundle.expires_in,
        user=UserResponse.model_validate(bundle.user),
    )


@auth_router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: Request,
    response: Response,
    session: DbSession,
    settings: AppSettings,
) -> TokenResponse | FastOrjsonResponse:
    refresh_token = request.cookies.get(settings.refresh_cookie_name)
    try:
        bundle = await service.rotate_refresh_session(
            session,
            refresh_token=refresh_token,
            settings=settings,
        )
    except HTTPException as exc:
        err_resp = FastOrjsonResponse(status_code=exc.status_code, content={"detail": exc.detail})
        clear_refresh_cookie(err_resp, settings)
        return err_resp
    set_refresh_cookie(response, bundle.refresh_token, settings)
    return TokenResponse(
        access_token=bundle.access_token,
        expires_in=bundle.expires_in,
        user=UserResponse.model_validate(bundle.user),
    )


@auth_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    session: DbSession,
    settings: AppSettings,
) -> Response:
    refresh_token = request.cookies.get(settings.refresh_cookie_name)
    await service.revoke_refresh_session(session, refresh_token=refresh_token)
    clear_refresh_cookie(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@auth_router.get("/me", response_model=UserResponse)
async def me(current_user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(current_user)


@users_router.get("", response_model=UserListResponse)
async def list_users(
    _admin: PlatformAdmin,
    session: DbSession,
    q: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> UserListResponse:
    users, total = await service.list_users(session, q=q, page=page, page_size=page_size)
    return UserListResponse(
        items=[UserResponse.model_validate(user) for user in users],
        total=total,
        page=page,
        page_size=page_size,
    )


@users_router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: CreateUserRequest,
    admin: PlatformAdmin,
    session: DbSession,
) -> UserResponse:
    created = await service.create_user_by_admin(session, actor=admin, payload=payload)
    return UserResponse.model_validate(created)


@users_router.patch("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: UUID,
    payload: UpdateUserRequest,
    admin: PlatformAdmin,
    session: DbSession,
) -> UserResponse:
    updated = await service.update_user_by_admin(
        session,
        actor=admin,
        user_id=user_id,
        payload=payload,
    )
    return UserResponse.model_validate(updated)


@users_router.post("/{user_id}/reset-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_user_password(
    user_id: UUID,
    payload: ResetPasswordRequest,
    admin: PlatformAdmin,
    session: DbSession,
) -> Response:
    await service.reset_user_password_by_admin(
        session,
        actor=admin,
        user_id=user_id,
        payload=payload,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
