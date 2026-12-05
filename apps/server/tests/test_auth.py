from __future__ import annotations

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from insight.core.config import Settings
from insight.models.governance import AuditLog
from insight.modules.auth.service import bootstrap_first_admin
from tests.conftest import login_as, seed_user


@pytest.mark.asyncio
async def test_bootstrap_admin_empty_db_only(db_session: AsyncSession) -> None:
    with pytest.raises(ValueError, match="at least 12"):
        await bootstrap_first_admin(
            db_session,
            email="short@example.com",
            password="short",
            display_name="Short",
        )

    admin = await bootstrap_first_admin(
        db_session,
        email="FirstAdmin@Example.com",
        password="BootstrapPassword123!",
        display_name="First Admin",
    )
    assert admin.email == "firstadmin@example.com"
    assert admin.global_role == "admin"

    with pytest.raises(RuntimeError, match="already contains users"):
        await bootstrap_first_admin(
            db_session,
            email="second@example.com",
            password="AnotherPassword123!",
            display_name="Second",
        )


@pytest.mark.asyncio
async def test_login_refresh_rotation_and_reuse_revokes_entire_family(
    app_client: httpx.AsyncClient,
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    seeded = await seed_user(
        db_session,
        email="rotator@example.com",
        password="RotatePassword123!",
        global_role="admin",
    )

    bad = await app_client.post(
        "/api/v1/auth/login",
        json={"email": seeded.user.email, "password": "wrong-password"},
    )
    assert bad.status_code == 401

    login_resp = await app_client.post(
        "/api/v1/auth/login",
        json={"email": seeded.user.email, "password": seeded.password},
    )
    assert login_resp.status_code == 200
    cookie_name = test_settings.refresh_cookie_name
    token_1 = login_resp.cookies.get(cookie_name)
    assert token_1 is not None
    access_1 = login_resp.json()["access_token"]

    me_resp = await app_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_1}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == seeded.user.email

    # First rotation succeeds and returns token_2.
    rot_resp = await app_client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": f"{cookie_name}={token_1}"},
    )
    assert rot_resp.status_code == 200
    token_2 = rot_resp.cookies.get(cookie_name)
    assert token_2 is not None
    assert token_2 != token_1

    # Replaying revoked token_1 triggers reuse detection and revokes the entire family.
    reuse_resp = await app_client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": f"{cookie_name}={token_1}"},
    )
    assert reuse_resp.status_code == 401
    assert "reuse" in reuse_resp.json()["detail"].lower()

    # Now even the newer token_2 from the same family MUST be rejected!
    after_reuse = await app_client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": f"{cookie_name}={token_2}"},
    )
    assert after_reuse.status_code == 401

    audit_rows = list(
        (
            await db_session.execute(
                select(AuditLog).where(
                    AuditLog.action == "auth.refresh_reuse_detected",
                    AuditLog.actor_user_id == seeded.user.id,
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(audit_rows) >= 1


@pytest.mark.asyncio
async def test_logout_revokes_refresh_cookie(
    app_client: httpx.AsyncClient,
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    seeded = await seed_user(db_session, email="logout@example.com", global_role="viewer")
    cookie_name = test_settings.refresh_cookie_name

    login_resp = await app_client.post(
        "/api/v1/auth/login",
        json={"email": seeded.user.email, "password": seeded.password},
    )
    refresh_token = login_resp.cookies.get(cookie_name)
    assert refresh_token is not None

    logout_resp = await app_client.post(
        "/api/v1/auth/logout",
        headers={"Cookie": f"{cookie_name}={refresh_token}"},
    )
    assert logout_resp.status_code == 204

    refresh_after = await app_client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": f"{cookie_name}={refresh_token}"},
    )
    assert refresh_after.status_code == 401


@pytest.mark.asyncio
async def test_admin_user_management_lifecycle(
    app_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    admin = await seed_user(db_session, email="admin@example.com", global_role="admin")
    viewer = await seed_user(db_session, email="viewer@example.com", global_role="viewer")

    viewer_headers = await login_as(app_client, viewer.user.email, viewer.password)
    forbidden = await app_client.get("/api/v1/users", headers=viewer_headers)
    assert forbidden.status_code == 403

    admin_headers = await login_as(app_client, admin.user.email, admin.password)

    # Create a new user
    create_resp = await app_client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "newdev@example.com",
            "display_name": "New Dev",
            "password": "InitialPassword123!",
            "global_role": "viewer",
        },
    )
    assert create_resp.status_code == 201
    new_user_id = create_resp.json()["id"]

    # New user can login
    new_headers = await login_as(app_client, "newdev@example.com", "InitialPassword123!")
    assert (await app_client.get("/api/v1/auth/me", headers=new_headers)).status_code == 200

    # Reset password revokes sessions & changes credential
    reset_resp = await app_client.post(
        f"/api/v1/users/{new_user_id}/reset-password",
        headers=admin_headers,
        json={"password": "UpdatedPassword456!"},
    )
    assert reset_resp.status_code == 204
    old_login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "newdev@example.com", "password": "InitialPassword123!"},
    )
    assert old_login.status_code == 401
    updated_headers = await login_as(app_client, "newdev@example.com", "UpdatedPassword456!")

    # Disable user immediately blocks existing access token
    disable_resp = await app_client.patch(
        f"/api/v1/users/{new_user_id}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert disable_resp.status_code == 200
    assert disable_resp.json()["is_active"] is False
    blocked_me = await app_client.get("/api/v1/auth/me", headers=updated_headers)
    assert blocked_me.status_code == 401

    # Admin cannot self-deactivate or self-demote
    self_disable = await app_client.patch(
        f"/api/v1/users/{admin.user.id}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert self_disable.status_code == 400
    self_demote = await app_client.patch(
        f"/api/v1/users/{admin.user.id}",
        headers=admin_headers,
        json={"global_role": "viewer"},
    )
    assert self_demote.status_code == 400

    # Intranet .local email domain is accepted while malformed email is rejected with 422.
    local_user = await app_client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "ops@internal.local",
            "display_name": "Intranet Ops",
            "password": "IntranetPassword123!",
            "global_role": "viewer",
        },
    )
    assert local_user.status_code == 201
    assert local_user.json()["email"] == "ops@internal.local"

    bad_email = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "not-an-email", "password": "IntranetPassword123!"},
    )
    assert bad_email.status_code == 422
