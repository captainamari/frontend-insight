<script setup lang="ts">
import { computed, ref } from "vue";
import { useRouter } from "vue-router";
import { useQuery } from "@tanstack/vue-query";
import { Plus, Search, Setting, User, UserFilled } from "@element-plus/icons-vue";
import { apiClient, unwrapApiResponse } from "@/api/client";
import type { ProjectSummary } from "@/api/types";
import AppEmptyState from "@/components/AppEmptyState.vue";
import CreateProjectDialog from "@/components/CreateProjectDialog.vue";
import { useAuthStore } from "@/stores/auth";

const router = useRouter();
const authStore = useAuthStore();

const searchInput = ref("");
const page = ref(1);
const pageSize = ref(12);
const createDialogOpen = ref(false);

const projectsQuery = useQuery({
  queryKey: ["projects", searchInput, page, pageSize],
  queryFn: async () => {
    const res = await apiClient.GET("/api/v1/projects", {
      params: {
        query: {
          q: searchInput.value.trim() || undefined,
          page: page.value,
          page_size: pageSize.value,
        },
      },
    });
    return unwrapApiResponse(res, "加载项目列表失败");
  },
});

const items = computed(() => projectsQuery.data.value?.items ?? []);
const total = computed(() => projectsQuery.data.value?.total ?? 0);

function roleLabel(role: ProjectSummary["my_role"]): string {
  const map: Record<ProjectSummary["my_role"], string> = {
    platform_admin: "平台管理员",
    owner: "项目负责人",
    admin: "项目管理员",
    viewer: "只读成员",
  };
  return map[role];
}

function openProject(projectId: string, subRoute = "overview"): void {
  void router.push({ path: `/projects/${projectId}/${subRoute}`, query: { range: "7d", env: "prod" } });
}

async function handleLogout(): Promise<void> {
  await authStore.logout();
  await router.replace({ name: "login" });
}
</script>

<template>
  <div class="min-h-screen bg-slate-50">
    <header class="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div class="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
        <div class="flex items-center gap-3">
          <div
            class="flex h-8 w-8 items-center justify-center rounded-lg bg-teal-700 text-sm font-bold text-white"
          >
            FI
          </div>
          <div>
            <div class="text-sm font-semibold text-slate-900">Frontend Insight</div>
            <div class="text-xs text-slate-500">项目工作空间</div>
          </div>
        </div>

        <div class="flex items-center gap-2">
          <el-button
            v-if="authStore.isPlatformAdmin"
            text
            :icon="UserFilled"
            data-testid="nav-admin-users"
            @click="router.push({ name: 'admin-users' })"
          >
            用户管理
          </el-button>

          <el-dropdown trigger="click">
            <el-button text class="text-slate-700" :icon="User">
              {{ authStore.user?.display_name }}
            </el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item disabled>{{ authStore.user?.email }}</el-dropdown-item>
                <el-dropdown-item divided @click="handleLogout">退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </div>
    </header>

    <main class="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
      <div class="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 class="text-2xl font-semibold tracking-tight text-slate-900">全部项目</h1>
          <p class="mt-1 text-sm text-slate-500">
            选择一个 Web 项目进入观测台，或由平台管理员创建新项目。
          </p>
        </div>

        <div class="flex flex-wrap items-center gap-3">
          <el-input
            v-model="searchInput"
            placeholder="搜索项目名称或 appId..."
            :prefix-icon="Search"
            clearable
            class="w-64!"
            data-testid="projects-search-input"
            @input="page = 1"
          />
          <el-button
            v-if="authStore.isPlatformAdmin"
            type="primary"
            :icon="Plus"
            data-testid="create-project-btn"
            @click="createDialogOpen = true"
          >
            新建项目
          </el-button>
        </div>
      </div>

      <div v-if="projectsQuery.isLoading.value" class="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        <div v-for="n in 3" :key="n" class="fi-surface p-5">
          <el-skeleton :rows="4" animated />
        </div>
      </div>

      <div v-else-if="items.length === 0" class="fi-surface">
        <AppEmptyState
          title="暂无可见项目"
          :description="
            authStore.isPlatformAdmin
              ? '点击右上角「新建项目」创建第一个接入项目。'
              : '您尚未被加入任何项目，请联系项目负责人或平台管理员授权。'
          "
        >
          <el-button
            v-if="authStore.isPlatformAdmin"
            type="primary"
            :icon="Plus"
            @click="createDialogOpen = true"
          >
            新建第一个项目
          </el-button>
        </AppEmptyState>
      </div>

      <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        <article
          v-for="proj in items"
          :key="proj.id"
          class="fi-surface group flex cursor-pointer flex-col justify-between p-5 transition hover:border-teal-600/50 hover:shadow-md"
          :data-testid="`project-card-${proj.app_id}`"
          @click="openProject(proj.id)"
        >
          <div>
            <div class="flex items-start justify-between gap-2">
              <div class="min-w-0">
                <h2 class="truncate text-base font-semibold text-slate-900 group-hover:text-teal-700">
                  {{ proj.name }}
                </h2>
                <code class="mt-0.5 inline-block text-xs text-slate-500">{{ proj.app_id }}</code>
              </div>
              <el-tag size="small" type="info" effect="plain">待接入</el-tag>
            </div>

            <div class="mt-4 grid grid-cols-3 gap-2 rounded-lg bg-slate-50 p-3 text-center">
              <div>
                <div class="text-lg font-semibold text-slate-900">{{ proj.module_count }}</div>
                <div class="text-xs text-slate-500">模块</div>
              </div>
              <div>
                <div class="text-lg font-semibold text-slate-900">{{ proj.page_count }}</div>
                <div class="text-xs text-slate-500">页面</div>
              </div>
              <div>
                <div class="text-lg font-semibold text-slate-900">{{ proj.member_count }}</div>
                <div class="text-xs text-slate-500">成员</div>
              </div>
            </div>
          </div>

          <div class="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
            <el-tag size="small" :type="proj.can_manage ? 'success' : 'info'">
              {{ roleLabel(proj.my_role) }}
            </el-tag>
            <el-button
              text
              size="small"
              :icon="Setting"
              @click.stop="openProject(proj.id, 'settings')"
            >
              设置
            </el-button>
          </div>
        </article>
      </div>

      <div v-if="total > pageSize" class="flex justify-end">
        <el-pagination
          v-model:current-page="page"
          :page-size="pageSize"
          :total="total"
          layout="total, prev, pager, next"
          background
        />
      </div>
    </main>

    <CreateProjectDialog
      v-model="createDialogOpen"
      @created="(proj) => openProject(proj.id, 'settings')"
    />
  </div>
</template>
