"""Black-box HTTP smoke & auth/RBAC regression tests powered by captainamari/xat.

Run against a live Frontend Insight v2.0 stack (2-container Docker Compose or local uvicorn):
    uv --project apps/server run xatrun tests/api_regression --tag smoke -c 2 \
        --redact-http --junit-xml smoke.xml
"""

from __future__ import annotations

import os
from uuid import uuid4

import requests
from xat import BaseCase, case_meta, request

REFRESH_COOKIE_NAME = "insight_refresh_token"


class InsightApiCase(BaseCase):
    """Shared helper base case for black-box Frontend Insight API tests."""

    def setup(self, context: dict[str, object]) -> None:
        context["base_url"] = os.environ.get("INSIGHT_BASE_URL", "http://127.0.0.1:8000").rstrip(
            "/"
        )
        context["admin_email"] = os.environ.get("INSIGHT_ADMIN_EMAIL", "admin@internal.local")
        context["admin_password"] = os.environ.get("INSIGHT_ADMIN_PASSWORD", "AdminPassword123!")

    def url(self, path: str) -> str:
        return f"{self.context['base_url']}{path}"

    def login_session(self, email: str, password: str) -> tuple[requests.Session, str, dict]:
        session = requests.Session()
        self.addCleanup(session.close)
        resp = request(
            "POST",
            self.url("/api/v1/auth/login"),
            json={"email": email, "password": password},
            session=session,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        body = resp.json()
        return session, body["access_token"], body

    def auth_headers(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def create_temp_project(self, admin_token: str, prefix: str) -> dict:
        suffix = uuid4().hex[:8]
        resp = request(
            "POST",
            self.url("/api/v1/projects"),
            headers=self.auth_headers(admin_token),
            json={
                "app_id": f"{prefix}-{suffix}",
                "name": f"Smoke {prefix} {suffix}",
                "allowed_origins": ["https://smoke.internal"],
            },
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        project = resp.json()
        self.addCleanup(self.delete_project_best_effort, admin_token, project["id"])
        return project

    def delete_project_best_effort(self, admin_token: str, project_id: str) -> None:
        resp = request(
            "DELETE",
            self.url(f"/api/v1/projects/{project_id}"),
            headers=self.auth_headers(admin_token),
        )
        self.assertIn(resp.status_code, (204, 404), resp.text)

    def create_temp_user(self, admin_token: str, prefix: str, password: str) -> dict:
        suffix = uuid4().hex[:8]
        resp = request(
            "POST",
            self.url("/api/v1/users"),
            headers=self.auth_headers(admin_token),
            json={
                "email": f"{prefix}-{suffix}@smoke.local",
                "display_name": f"Smoke {prefix} {suffix}",
                "password": password,
                "global_role": "viewer",
            },
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        user = resp.json()
        self.addCleanup(self.deactivate_user_best_effort, admin_token, user["id"])
        return user

    def deactivate_user_best_effort(self, admin_token: str, user_id: str) -> None:
        resp = request(
            "PATCH",
            self.url(f"/api/v1/users/{user_id}"),
            headers=self.auth_headers(admin_token),
            json={"is_active": False},
        )
        self.assertIn(resp.status_code, (200, 404), resp.text)


@case_meta(tags=("smoke", "auth"))
class AuthAndProjectsSmokeTests(InsightApiCase):
    @case_meta(playbook_id="PB-P0-HEALTH-AUTH", tags=("smoke", "auth"))
    def test_health_and_admin_login_me(self) -> None:
        live = request("GET", self.url("/health/live"))
        self.assertEqual(live.status_code, 200, live.text)
        self.assertEqual(live.json()["status"], "ok")

        ready = request("GET", self.url("/health/ready"))
        self.assertEqual(ready.status_code, 200, ready.text)
        self.assertEqual(ready.json()["status"], "ready")
        self.assertEqual(ready.json()["database"], "ok")

        unauth = request("GET", self.url("/api/v1/auth/me"))
        self.assertEqual(unauth.status_code, 401, unauth.text)

        session, access_token, _ = self.login_session(
            str(self.context["admin_email"]),
            str(self.context["admin_password"]),
        )
        self.assertIn(REFRESH_COOKIE_NAME, session.cookies)

        me = request(
            "GET",
            self.url("/api/v1/auth/me"),
            headers=self.auth_headers(access_token),
        )
        self.assertEqual(me.status_code, 200, me.text)
        self.assertEqual(me.json()["global_role"], "admin")

    @case_meta(playbook_id="PB-P0-REFRESH-ROTATION", tags=("smoke", "auth"))
    def test_refresh_rotation_and_reuse_family_revocation(self) -> None:
        session, _, _ = self.login_session(
            str(self.context["admin_email"]),
            str(self.context["admin_password"]),
        )
        token_1 = session.cookies.get(REFRESH_COOKIE_NAME)
        self.assertIsNotNone(token_1)

        rot = request("POST", self.url("/api/v1/auth/refresh"), session=session)
        self.assertEqual(rot.status_code, 200, rot.text)
        token_2 = session.cookies.get(REFRESH_COOKIE_NAME)
        self.assertIsNotNone(token_2)
        self.assertNotEqual(token_1, token_2)

        # Replay stale token_1 -> must trigger reuse detection and revoke family.
        replay = request(
            "POST",
            self.url("/api/v1/auth/refresh"),
            cookies={REFRESH_COOKIE_NAME: str(token_1)},
        )
        self.assertEqual(replay.status_code, 401, replay.text)

        # Even token_2 in the same family must now fail with 401.
        after_reuse = request(
            "POST",
            self.url("/api/v1/auth/refresh"),
            cookies={REFRESH_COOKIE_NAME: str(token_2)},
        )
        self.assertEqual(after_reuse.status_code, 401, after_reuse.text)

    @case_meta(playbook_id="PB-P0-PROJECT-CRUD", tags=("smoke", "projects"))
    def test_project_module_page_crud(self) -> None:
        _, admin_token, _ = self.login_session(
            str(self.context["admin_email"]),
            str(self.context["admin_password"]),
        )
        project = self.create_temp_project(admin_token, "crud")
        pid = project["id"]

        mod_resp = request(
            "POST",
            self.url(f"/api/v1/projects/{pid}/modules"),
            headers=self.auth_headers(admin_token),
            json={"module_key": "core", "name": "Core Module", "display_order": 1},
        )
        self.assertEqual(mod_resp.status_code, 201, mod_resp.text)
        mod_id = mod_resp.json()["id"]

        page_resp = request(
            "POST",
            self.url(f"/api/v1/projects/{pid}/pages"),
            headers=self.auth_headers(admin_token),
            json={
                "page_route": "/dashboard",
                "name": "Dashboard",
                "module_id": mod_id,
                "is_core": True,
            },
        )
        self.assertEqual(page_resp.status_code, 201, page_resp.text)
        self.assertEqual(page_resp.json()["module_name"], "Core Module")

        detail = request(
            "GET",
            self.url(f"/api/v1/projects/{pid}"),
            headers=self.auth_headers(admin_token),
        )
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertEqual(detail.json()["module_count"], 1)
        self.assertEqual(detail.json()["page_count"], 1)

    @case_meta(playbook_id="PB-P0-CROSS-PROJECT-403", tags=("smoke", "auth", "projects"))
    def test_cross_project_rbac_403_isolation(self) -> None:
        _, admin_token, _ = self.login_session(
            str(self.context["admin_email"]),
            str(self.context["admin_password"]),
        )
        proj_a = self.create_temp_project(admin_token, "rbac-a")
        proj_b = self.create_temp_project(admin_token, "rbac-b")
        user_pw = "SmokeUserPass123!"
        user = self.create_temp_user(admin_token, "owner", user_pw)

        add_member = request(
            "POST",
            self.url(f"/api/v1/projects/{proj_a['id']}/members"),
            headers=self.auth_headers(admin_token),
            json={"user_id": user["id"], "role": "owner", "can_read_diagnostics": True},
        )
        self.assertEqual(add_member.status_code, 201, add_member.text)

        _, user_token, _ = self.login_session(user["email"], user_pw)

        # Owner can manage Project A.
        patch_a = request(
            "PATCH",
            self.url(f"/api/v1/projects/{proj_a['id']}"),
            headers=self.auth_headers(user_token),
            json={"name": "Owner Updated Project A"},
        )
        self.assertEqual(patch_a.status_code, 200, patch_a.text)

        # Cross-project access to Project B MUST return 403.
        get_b = request(
            "GET",
            self.url(f"/api/v1/projects/{proj_b['id']}"),
            headers=self.auth_headers(user_token),
        )
        self.assertEqual(get_b.status_code, 403, get_b.text)

        # Downgrading to viewer immediately revokes write permission on Project A.
        demote = request(
            "PATCH",
            self.url(f"/api/v1/projects/{proj_a['id']}/members/{user['id']}"),
            headers=self.auth_headers(admin_token),
            json={"role": "viewer"},
        )
        self.assertEqual(demote.status_code, 200, demote.text)

        viewer_patch = request(
            "PATCH",
            self.url(f"/api/v1/projects/{proj_a['id']}"),
            headers=self.auth_headers(user_token),
            json={"name": "Viewer Must Not Write"},
        )
        self.assertEqual(viewer_patch.status_code, 403, viewer_patch.text)
