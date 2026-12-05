from __future__ import annotations

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from insight.models.governance import AuditLog
from tests.conftest import login_as, seed_user


@pytest.mark.asyncio
async def test_four_role_rbac_and_cross_project_isolation(
    app_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    admin = await seed_user(db_session, email="plat-admin@example.com", global_role="admin")
    owner = await seed_user(db_session, email="proj-owner@example.com", global_role="viewer")
    proj_admin = await seed_user(db_session, email="proj-admin@example.com", global_role="viewer")
    viewer = await seed_user(db_session, email="proj-viewer@example.com", global_role="viewer")
    outsider = await seed_user(db_session, email="outsider@example.com", global_role="viewer")

    admin_hdr = await login_as(app_client, admin.user.email, admin.password)
    owner_hdr = await login_as(app_client, owner.user.email, owner.password)
    proj_admin_hdr = await login_as(app_client, proj_admin.user.email, proj_admin.password)
    viewer_hdr = await login_as(app_client, viewer.user.email, viewer.password)
    outsider_hdr = await login_as(app_client, outsider.user.email, outsider.password)

    # Non-platform-admin cannot create projects
    assert (
        await app_client.post(
            "/api/v1/projects",
            headers=owner_hdr,
            json={"app_id": "denied-app", "name": "Denied"},
        )
    ).status_code == 403

    # Platform admin creates Project A and Project B
    proj_a = (
        await app_client.post(
            "/api/v1/projects",
            headers=admin_hdr,
            json={
                "app_id": "alpha-web",
                "name": "Alpha Web",
                "allowed_origins": ["https://alpha.internal"],
            },
        )
    ).json()
    proj_b = (
        await app_client.post(
            "/api/v1/projects",
            headers=admin_hdr,
            json={"app_id": "beta-web", "name": "Beta Web"},
        )
    ).json()
    pid_a, pid_b = proj_a["id"], proj_b["id"]

    # Assign owner to Project A
    add_owner = await app_client.post(
        f"/api/v1/projects/{pid_a}/members",
        headers=admin_hdr,
        json={"email": owner.user.email, "role": "owner", "can_read_diagnostics": True},
    )
    assert add_owner.status_code == 201

    # Owner (non-global-admin) has TRUE write permission on Project A:
    # 1) Add project admin and viewer to Project A
    add_padmin = await app_client.post(
        f"/api/v1/projects/{pid_a}/members",
        headers=owner_hdr,
        json={"email": proj_admin.user.email, "role": "admin", "can_read_diagnostics": False},
    )
    assert add_padmin.status_code == 201

    add_viewer = await app_client.post(
        f"/api/v1/projects/{pid_a}/members",
        headers=owner_hdr,
        json={"email": viewer.user.email, "role": "viewer", "can_read_diagnostics": False},
    )
    assert add_viewer.status_code == 201

    # 2) Patch Project A settings
    patch_a = await app_client.patch(
        f"/api/v1/projects/{pid_a}",
        headers=owner_hdr,
        json={"name": "Alpha Web Updated", "raw_retention_days": 60},
    )
    assert patch_a.status_code == 200
    assert patch_a.json()["name"] == "Alpha Web Updated"
    assert patch_a.json()["my_role"] == "owner"
    assert patch_a.json()["can_manage"] is True

    # 3) Project admin can manage modules & pages on Project A, but cannot demote/promote owner
    mod_resp = await app_client.post(
        f"/api/v1/projects/{pid_a}/modules",
        headers=proj_admin_hdr,
        json={"module_key": "energy", "name": "Energy Overview", "display_order": 1},
    )
    assert mod_resp.status_code == 201
    mod_a_id = mod_resp.json()["id"]

    page_resp = await app_client.post(
        f"/api/v1/projects/{pid_a}/pages",
        headers=proj_admin_hdr,
        json={
            "page_route": "/energy/overview",
            "name": "Energy Dashboard",
            "module_id": mod_a_id,
            "is_core": True,
        },
    )
    assert page_resp.status_code == 201
    assert page_resp.json()["module_name"] == "Energy Overview"
    page_a_id = page_resp.json()["id"]

    # Project admin cannot demote owner
    demote_owner = await app_client.patch(
        f"/api/v1/projects/{pid_a}/members/{owner.user.id}",
        headers=proj_admin_hdr,
        json={"role": "viewer"},
    )
    assert demote_owner.status_code == 403

    # Viewer can read Project A + modules + pages + members, but CANNOT mutate any of them
    assert (
        await app_client.get(f"/api/v1/projects/{pid_a}", headers=viewer_hdr)
    ).status_code == 200
    assert (
        await app_client.get(f"/api/v1/projects/{pid_a}/modules", headers=viewer_hdr)
    ).status_code == 200
    assert (
        await app_client.get(f"/api/v1/projects/{pid_a}/pages", headers=viewer_hdr)
    ).status_code == 200
    assert (
        await app_client.get(f"/api/v1/projects/{pid_a}/members", headers=viewer_hdr)
    ).status_code == 200

    assert (
        await app_client.patch(
            f"/api/v1/projects/{pid_a}",
            headers=viewer_hdr,
            json={"name": "Should Fail"},
        )
    ).status_code == 403
    assert (
        await app_client.post(
            f"/api/v1/projects/{pid_a}/modules",
            headers=viewer_hdr,
            json={"module_key": "nope", "name": "Nope"},
        )
    ).status_code == 403
    assert (
        await app_client.delete(
            f"/api/v1/projects/{pid_a}/pages/{page_a_id}",
            headers=viewer_hdr,
        )
    ).status_code == 403
    assert (
        await app_client.post(
            f"/api/v1/projects/{pid_a}/members",
            headers=viewer_hdr,
            json={"email": outsider.user.email, "role": "viewer"},
        )
    ).status_code == 403

    # Cross-project isolation: owner/admin/viewer of A and outsider MUST get 403 on Project B
    for hdr in (owner_hdr, proj_admin_hdr, viewer_hdr, outsider_hdr):
        assert (await app_client.get(f"/api/v1/projects/{pid_b}", headers=hdr)).status_code == 403
        assert (
            await app_client.get(f"/api/v1/projects/{pid_b}/modules", headers=hdr)
        ).status_code == 403
        assert (
            await app_client.patch(
                f"/api/v1/projects/{pid_b}",
                headers=hdr,
                json={"name": "Cross Hack"},
            )
        ).status_code == 403

    # Outsider gets 403 on Project A and empty project list
    assert (
        await app_client.get(f"/api/v1/projects/{pid_a}", headers=outsider_hdr)
    ).status_code == 403
    outsider_list = (await app_client.get("/api/v1/projects", headers=outsider_hdr)).json()
    assert outsider_list["total"] == 0
    assert outsider_list["items"] == []

    # Cross-project module_id binding must fail with 400
    cross_page = await app_client.post(
        f"/api/v1/projects/{pid_b}/pages",
        headers=admin_hdr,
        json={"page_route": "/cross", "name": "Cross", "module_id": mod_a_id},
    )
    assert cross_page.status_code == 400

    # Verify audit logs recorded key mutations for Project A
    actions = list(
        (
            await db_session.execute(
                select(AuditLog.action).where(AuditLog.project_id == proj_a["id"])
            )
        )
        .scalars()
        .all()
    )
    for expected in (
        "project.created",
        "project.updated",
        "member.added",
        "module.created",
        "page.created",
    ):
        assert expected in actions
