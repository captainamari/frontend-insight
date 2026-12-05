import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const ADMIN_EMAIL = process.env.INSIGHT_ADMIN_EMAIL || "admin@internal.local";
const ADMIN_PASSWORD = process.env.INSIGHT_ADMIN_PASSWORD || "AdminPassword123!";

async function apiLogin(
  request: APIRequestContext,
  email: string,
  password: string,
): Promise<string> {
  const resp = await request.post("/api/v1/auth/login", {
    data: { email, password },
  });
  expect(resp.ok()).toBeTruthy();
  const body = (await resp.json()) as { access_token: string };
  return body.access_token;
}

async function uiLogin(page: Page, email: string, password: string): Promise<void> {
  await page.goto("/login");
  await page.getByTestId("login-email").fill(email);
  await page.getByTestId("login-password").fill(password);
  await page.getByTestId("login-submit").click();
  await expect(page).toHaveURL(/\/projects/);
}

test("P0 end-to-end: login, project creation, RBAC owner/viewer/403, and URL state reload", async ({
  page,
  request,
  browserName,
}) => {
  const suffix = `${browserName}-${Date.now().toString(36)}`;
  const appIdA = `e2e-a-${suffix}`.toLowerCase();
  const appIdB = `e2e-b-${suffix}`.toLowerCase();
  const ownerEmail = `owner-${suffix}@e2e.local`;
  const viewerEmail = `viewer-${suffix}@e2e.local`;
  const memberPassword = "E2eMemberPass123!";

  const adminToken = await apiLogin(request, ADMIN_EMAIL, ADMIN_PASSWORD);
  const createdProjectIds: string[] = [];
  const createdUserIds: string[] = [];

  try {
    // Seed owner user, viewer user, and an isolated second project B via API for RBAC check.
    for (const u of [
      { email: ownerEmail, display_name: "E2E Owner" },
      { email: viewerEmail, display_name: "E2E Viewer" },
    ]) {
      const res = await request.post("/api/v1/users", {
        headers: { Authorization: `Bearer ${adminToken}` },
        data: { ...u, password: memberPassword, global_role: "viewer" },
      });
      expect(res.status()).toBe(201);
      const userBody = (await res.json()) as { id: string };
      createdUserIds.push(userBody.id);
    }

    const projBRes = await request.post("/api/v1/projects", {
      headers: { Authorization: `Bearer ${adminToken}` },
      data: { app_id: appIdB, name: `Isolated ${suffix}` },
    });
    expect(projBRes.status()).toBe(201);
    const projB = (await projBRes.json()) as { id: string };
    createdProjectIds.push(projB.id);

    // 1. Admin logs in via UI and creates Project A in dialog.
    await uiLogin(page, ADMIN_EMAIL, ADMIN_PASSWORD);
    await page.getByTestId("create-project-btn").click();
    await page.getByTestId("project-name-input").fill(`E2E Portal ${suffix}`);
    await page.getByTestId("project-appid-input").fill(appIdA);
    await page.getByTestId("project-create-submit").click();

    await expect(page).toHaveURL(/\/projects\/[0-9a-f-]+\/settings/);
    const projectAId = page.url().match(/\/projects\/([0-9a-f-]+)\//)?.[1];
    expect(projectAId).toBeTruthy();
    if (projectAId) createdProjectIds.push(projectAId);

    // 2. Admin switches to Members tab and adds owner + viewer.
    await page.getByRole("tab", { name: "成员权限" }).click();
    await page.getByTestId("add-member-btn").click();
    await page.getByTestId("member-email-input").fill(ownerEmail);
    await page.getByTestId("member-role-select").click();
    await page.getByRole("option", { name: /owner/ }).click();
    await page.getByTestId("member-add-submit").click();
    await expect(page.getByText(ownerEmail)).toBeVisible();

    await page.getByTestId("add-member-btn").click();
    await page.getByTestId("member-email-input").fill(viewerEmail);
    await page.getByTestId("member-add-submit").click();
    await expect(page.getByText(viewerEmail)).toBeVisible();

    // 3. Verify global env & range URL state persists across page reload.
    await page.getByTestId("global-env-select").click();
    await page.getByRole("option", { name: "staging", exact: true }).click();
    await page.getByTestId("global-range-select").click();
    await page.getByRole("option", { name: "最近 30 天" }).click();
    await expect(page).toHaveURL(/env=staging/);
    await expect(page).toHaveURL(/range=30d/);

    await page.reload();
    await expect(page).toHaveURL(/env=staging/);
    await expect(page).toHaveURL(/range=30d/);

    // 4. Logout and login as project owner -> verify owner can create module and page.
    await page.context().clearCookies();
    await uiLogin(page, ownerEmail, memberPassword);
    await expect(page.getByTestId(`project-card-${appIdA}`)).toBeVisible();
    await expect(page.getByTestId(`project-card-${appIdB}`)).toHaveCount(0);

    await page.goto(`/projects/${projectAId}/settings?tab=modules&env=prod&range=7d`);
    await page.getByTestId("add-module-btn").click();
    await page.getByTestId("module-name-input").fill("核心能耗");
    await page.getByTestId("module-key-input").fill("energy");
    await page.getByTestId("module-save-btn").click();
    await expect(page.getByText("核心能耗")).toBeVisible();

    await page.getByRole("tab", { name: "页面定义" }).click();
    await page.getByTestId("add-page-btn").click();
    await page.getByTestId("page-name-input").fill("能源总览");
    await page.getByTestId("page-route-input").fill("/energy/overview");
    await page.getByTestId("page-save-btn").click();
    await expect(page.getByText("/energy/overview")).toBeVisible();

    // Verify Overview page renders <AppChart> cleanly with module/page distribution.
    await page.goto(`/projects/${projectAId}/overview?env=prod&range=7d`);
    await expect(page.locator("canvas").first()).toBeVisible();

    // 5. Logout and login as viewer -> verify read-only settings and 403 on Project B.
    await page.context().clearCookies();
    await uiLogin(page, viewerEmail, memberPassword);
    await page.goto(`/projects/${projectAId}/settings?tab=modules`);
    await expect(page.getByText("核心能耗")).toBeVisible();
    await expect(page.getByTestId("add-module-btn")).toHaveCount(0);

    await page.goto(`/projects/${projB.id}/overview`);
    await expect(page.getByTestId("project-forbidden-state")).toBeVisible();
  } finally {
    for (const pid of createdProjectIds) {
      await request
        .delete(`/api/v1/projects/${pid}`, {
          headers: { Authorization: `Bearer ${adminToken}` },
        })
        .catch(() => {});
    }
    for (const uid of createdUserIds) {
      await request
        .patch(`/api/v1/users/${uid}`, {
          headers: { Authorization: `Bearer ${adminToken}` },
          data: { is_active: false },
        })
        .catch(() => {});
    }
  }
});
