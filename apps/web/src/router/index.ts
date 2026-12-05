import { createRouter, createWebHistory } from "vue-router";
import { useAuthStore } from "@/stores/auth";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/",
      redirect: "/projects",
    },
    {
      path: "/login",
      name: "login",
      component: () => import("@/pages/LoginPage.vue"),
      meta: { public: true, title: "登录 — Frontend Insight" },
    },
    {
      path: "/projects",
      name: "projects",
      component: () => import("@/pages/ProjectsPage.vue"),
      meta: { title: "全部项目 — Frontend Insight" },
    },
    {
      path: "/admin/users",
      name: "admin-users",
      component: () => import("@/pages/AdminUsersPage.vue"),
      meta: { requiresAdmin: true, title: "用户管理 — Frontend Insight" },
    },
    {
      path: "/projects/:id",
      component: () => import("@/layouts/AppLayout.vue"),
      redirect: (to) => ({
        path: `/projects/${String(to.params.id)}/overview`,
        query: to.query,
      }),
      children: [
        {
          path: "overview",
          name: "project-overview",
          component: () => import("@/pages/ProjectOverviewPage.vue"),
          meta: { title: "项目概览 — Frontend Insight" },
        },
        {
          path: "usage",
          name: "project-usage",
          component: () => import("@/pages/ProjectModuleStubPage.vue"),
          meta: { title: "运营分析 — Frontend Insight" },
        },
        {
          path: "quality",
          name: "project-quality",
          component: () => import("@/pages/ProjectModuleStubPage.vue"),
          meta: { title: "质量与诊断 — Frontend Insight" },
        },
        {
          path: "tasks",
          name: "project-tasks",
          component: () => import("@/pages/ProjectModuleStubPage.vue"),
          meta: { title: "任务与漏斗 — Frontend Insight" },
        },
        {
          path: "settings",
          name: "project-settings",
          component: () => import("@/pages/ProjectSettingsPage.vue"),
          meta: { title: "项目设置 — Frontend Insight" },
        },
      ],
    },
    {
      path: "/:pathMatch(.*)*",
      redirect: "/projects",
    },
  ],
});

router.beforeEach(async (to) => {
  const authStore = useAuthStore();
  if (!authStore.initialized) {
    await authStore.bootstrap();
  }

  if (to.meta.public) {
    if (authStore.isAuthenticated && to.name === "login") {
      return { name: "projects" };
    }
    return true;
  }

  if (!authStore.isAuthenticated) {
    return {
      name: "login",
      query: { redirect: to.fullPath },
    };
  }

  if (to.meta.requiresAdmin && !authStore.isPlatformAdmin) {
    return { name: "projects" };
  }

  return true;
});

router.afterEach((to) => {
  if (typeof to.meta.title === "string") {
    document.title = to.meta.title;
  }
});

export default router;
