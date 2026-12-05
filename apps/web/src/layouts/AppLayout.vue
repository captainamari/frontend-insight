<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useQuery } from "@tanstack/vue-query";
import {
  ArrowLeft,
  DataAnalysis,
  Menu as MenuIcon,
  Monitor,
  Odometer,
  Operation,
  Setting,
  User,
} from "@element-plus/icons-vue";
import { ApiRequestError, apiClient, unwrapApiResponse } from "@/api/client";
import {
  ENV_OPTIONS,
  TIME_RANGE_OPTIONS,
  useQueryFilters,
  type AppEnvironment,
  type TimeRangePreset,
} from "@/composables/useQueryFilters";
import { useAuthStore } from "@/stores/auth";
import { useContextStore } from "@/stores/context";

const route = useRoute();
const router = useRouter();
const authStore = useAuthStore();
const contextStore = useContextStore();
const filters = useQueryFilters();

const mobileDrawerOpen = ref(false);
const projectId = computed(() => String(route.params.id ?? ""));

const projectQuery = useQuery({
  queryKey: ["project", projectId],
  enabled: computed(() => Boolean(projectId.value)),
  retry: (failureCount, err) => {
    if (err instanceof ApiRequestError && (err.status === 403 || err.status === 404)) {
      return false;
    }
    return failureCount < 1;
  },
  queryFn: async () => {
    const res = await apiClient.GET("/api/v1/projects/{project_id}", {
      params: { path: { project_id: projectId.value } },
    });
    return unwrapApiResponse(res, "加载项目信息失败");
  },
});

watch(
  () => projectQuery.data.value,
  (proj) => {
    contextStore.setActiveProject(proj ?? null);
  },
  { immediate: true },
);

const errorStatus = computed(() => {
  const err = projectQuery.error.value;
  return err instanceof ApiRequestError ? err.status : null;
});

const navItems = computed(() => [
  { key: "project-overview", label: "项目概览", icon: Odometer, path: `/projects/${projectId.value}/overview` },
  { key: "project-usage", label: "运营分析", icon: DataAnalysis, path: `/projects/${projectId.value}/usage` },
  { key: "project-quality", label: "质量与诊断", icon: Monitor, path: `/projects/${projectId.value}/quality` },
  { key: "project-tasks", label: "任务与漏斗", icon: Operation, path: `/projects/${projectId.value}/tasks` },
  { key: "project-settings", label: "项目设置", icon: Setting, path: `/projects/${projectId.value}/settings` },
]);

const activePath = computed(() => route.path);

function navigateModule(path: string): void {
  mobileDrawerOpen.value = false;
  void router.push({ path, query: filters.preservedQuery.value });
}

async function handleLogout(): Promise<void> {
  await authStore.logout();
  contextStore.setActiveProject(null);
  await router.replace({ name: "login" });
}
</script>

<template>
  <div class="flex min-h-screen bg-slate-50 text-slate-900">
    <!-- Desktop Sidebar -->
    <aside class="hidden w-60 shrink-0 flex-col border-r border-slate-200 bg-white lg:flex">
      <div class="flex h-16 items-center gap-3 border-b border-slate-200 px-5">
        <div
          class="flex h-8 w-8 items-center justify-center rounded-lg bg-teal-700 text-sm font-bold text-white"
        >
          FI
        </div>
        <div class="min-w-0">
          <div class="truncate text-sm font-semibold text-slate-900">Frontend Insight</div>
          <div class="text-xs text-slate-500">v2.0 观测台</div>
        </div>
      </div>

      <div class="border-b border-slate-100 p-3">
        <el-button
          text
          class="w-full justify-start text-slate-600"
          :icon="ArrowLeft"
          @click="router.push({ name: 'projects' })"
        >
          返回全部项目
        </el-button>
      </div>

      <nav class="flex-1 space-y-1 p-3">
        <button
          v-for="item in navItems"
          :key="item.key"
          type="button"
          class="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm font-medium transition-colors"
          :class="
            activePath === item.path
              ? 'bg-teal-50 text-teal-800'
              : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
          "
          @click="navigateModule(item.path)"
        >
          <el-icon :size="17"><component :is="item.icon" /></el-icon>
          <span>{{ item.label }}</span>
        </button>
      </nav>
    </aside>

    <!-- Mobile Navigation Drawer -->
    <el-drawer v-model="mobileDrawerOpen" direction="ltr" size="256px" title="项目导航">
      <div class="space-y-2">
        <el-button
          text
          class="w-full justify-start"
          :icon="ArrowLeft"
          @click="
            mobileDrawerOpen = false;
            router.push({ name: 'projects' });
          "
        >
          返回全部项目
        </el-button>
        <button
          v-for="item in navItems"
          :key="item.key"
          type="button"
          class="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm font-medium"
          :class="
            activePath === item.path
              ? 'bg-teal-50 text-teal-800'
              : 'text-slate-600 hover:bg-slate-100'
          "
          @click="navigateModule(item.path)"
        >
          <el-icon :size="17"><component :is="item.icon" /></el-icon>
          <span>{{ item.label }}</span>
        </button>
      </div>
    </el-drawer>

    <!-- Main Workspace -->
    <div class="flex min-w-0 flex-1 flex-col">
      <header
        class="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white/95 px-4 py-3 backdrop-blur sm:px-6"
      >
        <div class="flex min-w-0 items-center gap-3">
          <el-button
            class="lg:hidden!"
            :icon="MenuIcon"
            circle
            text
            @click="mobileDrawerOpen = true"
          />
          <div class="min-w-0">
            <div class="flex items-center gap-2">
              <h1 class="truncate text-base font-semibold text-slate-900">
                {{ projectQuery.data.value?.name ?? "加载项目中..." }}
              </h1>
              <el-tag v-if="projectQuery.data.value" size="small" effect="plain">
                {{ projectQuery.data.value.app_id }}
              </el-tag>
            </div>
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-2.5">
          <el-select
            :model-value="filters.env.value"
            size="default"
            class="w-28"
            aria-label="环境筛选"
            data-testid="global-env-select"
            @change="(v: AppEnvironment) => filters.setEnv(v)"
          >
            <el-option
              v-for="opt in ENV_OPTIONS"
              :key="opt.value"
              :label="opt.label"
              :value="opt.value"
            />
          </el-select>

          <el-select
            :model-value="filters.range.value"
            size="default"
            class="w-36"
            aria-label="时间范围"
            data-testid="global-range-select"
            @change="(v: TimeRangePreset) => filters.setRange(v)"
          >
            <el-option
              v-for="opt in TIME_RANGE_OPTIONS"
              :key="opt.value"
              :label="opt.label"
              :value="opt.value"
            />
          </el-select>

          <el-date-picker
            v-if="filters.range.value === 'custom'"
            :model-value="filters.customRange.value"
            type="daterange"
            value-format="YYYY-MM-DD"
            range-separator="至"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            class="w-64!"
            @update:model-value="(val: [string, string] | null) => filters.setCustomDates(val)"
          />

          <el-dropdown trigger="click">
            <el-button text class="flex items-center gap-1.5 text-slate-700">
              <el-icon><User /></el-icon>
              <span class="hidden sm:inline">{{ authStore.user?.display_name }}</span>
            </el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item disabled>
                  {{ authStore.user?.email }}
                </el-dropdown-item>
                <el-dropdown-item
                  v-if="authStore.isPlatformAdmin"
                  divided
                  @click="router.push({ name: 'admin-users' })"
                >
                  平台用户管理
                </el-dropdown-item>
                <el-dropdown-item divided @click="handleLogout">退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>

      <main class="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
        <div
          v-if="errorStatus === 403"
          class="fi-surface p-10 text-center"
          data-testid="project-forbidden-state"
        >
          <el-result
            icon="error"
            title="403 无权访问此项目"
            sub-title="您的账号不在该项目成员列表中，请联系项目负责人或平台管理员授权。"
          >
            <template #extra>
              <el-button type="primary" @click="router.push({ name: 'projects' })">
                返回我的项目列表
              </el-button>
            </template>
          </el-result>
        </div>

        <div v-else-if="projectQuery.isError.value" class="fi-surface p-10 text-center">
          <el-result
            icon="warning"
            title="无法加载项目"
            :sub-title="projectQuery.error.value?.message || '请稍后重试'"
          >
            <template #extra>
              <el-button type="primary" @click="router.push({ name: 'projects' })">
                返回全部项目
              </el-button>
            </template>
          </el-result>
        </div>

        <div v-else-if="projectQuery.isLoading.value" class="fi-surface p-8">
          <el-skeleton :rows="6" animated />
        </div>

        <router-view v-else-if="projectQuery.data.value" :project="projectQuery.data.value" />
      </main>
    </div>
  </div>
</template>
