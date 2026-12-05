from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from insight.core.audit import record_audit
from insight.core.config import Settings
from insight.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from insight.models.auth import AuthSession, User
from insight.schemas.auth import (
    CreateUserRequest,
    ResetPasswordRequest,
    UpdateUserRequest,
)


@dataclass(frozen=True)
class AuthTokenBundle:
    access_token: str
    expires_in: int
    refresh_token: str
    user: User


async def _issue_session_tokens(
    session: AsyncSession,
    *,
    user: User,
    family_id: UUID,
    settings: Settings,
) -> AuthTokenBundle:
    raw_refresh = generate_refresh_token()
    now = datetime.now(UTC)
    auth_session = AuthSession(
        user_id=user.id,
        family_id=family_id,
        refresh_token_hash=hash_token(raw_refresh),
        expires_at=now + timedelta(days=settings.refresh_token_expire_days),
        last_seen_at=now,
    )
    session.add(auth_session)
    access_token, expires_in = create_access_token(
        user_id=user.id,
        global_role=user.global_role,
        settings=settings,
    )
    return AuthTokenBundle(
        access_token=access_token,
        expires_in=expires_in,
        refresh_token=raw_refresh,
        user=user,
    )


async def authenticate_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    settings: Settings,
) -> AuthTokenBundle:
    normalized_email = email.strip().lower()
    stmt = select(User).where(User.email == normalized_email)
    user = (await session.execute(stmt)).scalar_one_or_none()
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    bundle = await _issue_session_tokens(
        session,
        user=user,
        family_id=uuid4(),
        settings=settings,
    )
    await session.commit()
    return bundle


async def rotate_refresh_session(
    session: AsyncSession,
    *,
    refresh_token: str | None,
    settings: Settings,
) -> AuthTokenBundle:
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing refresh token",
        )

    token_digest = hash_token(refresh_token)
    stmt = (
        select(AuthSession).where(AuthSession.refresh_token_hash == token_digest).with_for_update()
    )
    stored = (await session.execute(stmt)).scalar_one_or_none()
    if stored is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    now = datetime.now(UTC)

    # Reuse detection: presenting an already-revoked token compromises the entire family.
    if stored.revoked_at is not None:
        await session.execute(
            update(AuthSession)
            .where(AuthSession.family_id == stored.family_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await record_audit(
            session,
            actor_user_id=stored.user_id,
            project_id=None,
            action="auth.refresh_reuse_detected",
            target_type="auth_session_family",
            target_id=stored.family_id,
            meta={"session_id": str(stored.id)},
        )
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected; session family revoked",
        )

    user = await session.get(User, stored.user_id)
    if stored.expires_at <= now or user is None or not user.is_active:
        stored.revoked_at = now
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session expired or user inactive",
        )

    stored.revoked_at = now
    stored.last_seen_at = now
    bundle = await _issue_session_tokens(
        session,
        user=user,
        family_id=stored.family_id,
        settings=settings,
    )
    await session.commit()
    return bundle


async def revoke_refresh_session(session: AsyncSession, *, refresh_token: str | None) -> None:
    if not refresh_token:
        return
    token_digest = hash_token(refresh_token)
    stmt = select(AuthSession).where(AuthSession.refresh_token_hash == token_digest)
    stored = (await session.execute(stmt)).scalar_one_or_none()
    if stored is None:
        return
    now = datetime.now(UTC)
    await session.execute(
        update(AuthSession)
        .where(AuthSession.family_id == stored.family_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await session.commit()


async def revoke_all_user_sessions(session: AsyncSession, *, user_id: UUID) -> None:
    now = datetime.now(UTC)
    await session.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def bootstrap_first_admin(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    display_name: str,
) -> User:
    if len(password) < 12:
        raise ValueError("Password must be at least 12 characters long")

    existing_count = (await session.execute(select(func.count(User.id)))).scalar_one()
    if existing_count > 0:
        raise RuntimeError("Database already contains users; create-admin only works on empty DB")

    admin = User(
        email=email.strip().lower(),
        display_name=display_name.strip(),
        password_hash=hash_password(password),
        global_role="admin",
        is_active=True,
    )
    session.add(admin)
    await session.flush()
    await record_audit(
        session,
        actor_user_id=admin.id,
        project_id=None,
        action="user.admin_bootstrapped",
        target_type="user",
        target_id=admin.id,
        meta={"email": admin.email},
    )
    await session.commit()
    await session.refresh(admin)
    return admin


async def list_users(
    session: AsyncSession,
    *,
    q: str | None,
    page: int,
    page_size: int,
) -> tuple[list[User], int]:
    stmt = select(User)
    count_stmt = select(func.count(User.id))
    if q:
        pattern = f"%{q.strip()}%"
        cond = or_(User.email.ilike(pattern), User.display_name.ilike(pattern))
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = (await session.execute(count_stmt)).scalar_one()
    stmt = stmt.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    users = list((await session.execute(stmt)).scalars().all())
    return users, total


async def create_user_by_admin(
    session: AsyncSession,
    *,
    actor: User,
    payload: CreateUserRequest,
) -> User:
    normalized_email = str(payload.email).strip().lower()
    existing = (
        await session.execute(select(User).where(User.email == normalized_email))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists",
        )

    user = User(
        email=normalized_email,
        display_name=payload.display_name.strip(),
        password_hash=hash_password(payload.password),
        global_role=payload.global_role,
        is_active=True,
    )
    session.add(user)
    await session.flush()
    await record_audit(
        session,
        actor_user_id=actor.id,
        project_id=None,
        action="user.created",
        target_type="user",
        target_id=user.id,
        meta={"email": user.email, "global_role": user.global_role},
    )
    await session.commit()
    await session.refresh(user)
    return user


async def update_user_by_admin(
    session: AsyncSession,
    *,
    actor: User,
    user_id: UUID,
    payload: UpdateUserRequest,
) -> User:
    target = await session.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if target.id == actor.id:
        if payload.is_active is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot deactivate your own account",
            )
        if payload.global_role is not None and payload.global_role != "admin":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot remove your own platform admin role",
            )

    changed: dict[str, object] = {}
    if payload.display_name is not None:
        target.display_name = payload.display_name.strip()
        changed["display_name"] = target.display_name
    if payload.global_role is not None:
        target.global_role = payload.global_role
        changed["global_role"] = target.global_role
    if payload.is_active is not None:
        target.is_active = payload.is_active
        changed["is_active"] = target.is_active
        if not payload.is_active:
            await revoke_all_user_sessions(session, user_id=target.id)

    await record_audit(
        session,
        actor_user_id=actor.id,
        project_id=None,
        action="user.updated",
        target_type="user",
        target_id=target.id,
        meta=changed,
    )
    await session.commit()
    await session.refresh(target)
    return target


async def reset_user_password_by_admin(
    session: AsyncSession,
    *,
    actor: User,
    user_id: UUID,
    payload: ResetPasswordRequest,
) -> None:
    target = await session.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    target.password_hash = hash_password(payload.password)
    await revoke_all_user_sessions(session, user_id=target.id)
    await record_audit(
        session,
        actor_user_id=actor.id,
        project_id=None,
        action="user.password_reset",
        target_type="user",
        target_id=target.id,
        meta={"email": target.email},
    )
    await session.commit()
