<script setup lang="ts">
import { computed } from "vue";
import { useRouter } from "vue-router";
import { useQuery } from "@tanstack/vue-query";
import type { EChartsCoreOption } from "echarts";
import { Setting } from "@element-plus/icons-vue";
import { apiClient, unwrapApiResponse } from "@/api/client";
import type { ProjectDetail } from "@/api/types";
import AppChart from "@/components/AppChart.vue";
import { useQueryFilters } from "@/composables/useQueryFilters";

const props = defineProps<{
  project: ProjectDetail;
}>();

const router = useRouter();
const filters = useQueryFilters();

const modulesQuery = useQuery({
  queryKey: ["project-modules", () => props.project.id],
  queryFn: async () => {
    const res = await apiClient.GET("/api/v1/projects/{project_id}/modules", {
      params: { path: { project_id: props.project.id } },
    });
    return unwrapApiResponse(res, "加载模块失败");
  },
});

const pagesQuery = useQuery({
  queryKey: ["project-pages", () => props.project.id],
  queryFn: async () => {
    const res = await apiClient.GET("/api/v1/projects/{project_id}/pages", {
      params: { path: { project_id: props.project.id } },
    });
    return unwrapApiResponse(res, "加载页面失败");
  },
});

const structureChartOption = computed<EChartsCoreOption | null>(() => {
  const modules = modulesQuery.data.value ?? [];
  const pages = pagesQuery.data.value ?? [];
  if (modules.length === 0 && pages.length === 0) {
    return null;
  }

  const countByModule = new Map<string, number>();
  for (const mod of modules) {
    countByModule.set(mod.name, 0);
  }
  let unassigned = 0;
  for (const pg of pages) {
    if (pg.module_name && countByModule.has(pg.module_name)) {
      countByModule.set(pg.module_name, (countByModule.get(pg.module_name) ?? 0) + 1);
    } else if (pg.module_name) {
      countByModule.set(pg.module_name, 1);
    } else {
      unassigned += 1;
    }
  }
  if (unassigned > 0) {
    countByModule.set("未归类页面", unassigned);
  }

  const labels = Array.from(countByModule.keys());
  const values = Array.from(countByModule.values());

  return {
    tooltip: { trigger: "axis" },
    grid: { left: 40, right: 20, top: 20, bottom: 32 },
    xAxis: { type: "category", data: labels, axisLine: { lineStyle: { color: "#cbd5e1" } } },
    yAxis: { type: "value", minInterval: 1, splitLine: { lineStyle: { color: "#f1f5f9" } } },
    series: [
      {
        name: "页面数量",
        type: "bar",
        barMaxWidth: 42,
        data: values,
        itemStyle: { color: "#0f766e", borderRadius: [6, 6, 0, 0] },
      },
    ],
  };
});
</script>

<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h2 class="text-xl font-semibold text-slate-900">项目概览</h2>
        <p class="mt-0.5 text-sm text-slate-500">
          当前筛选环境：<strong class="text-slate-700">{{ filters.env.value }}</strong> · 时间窗口：
          <strong class="text-slate-700">{{ filters.range.value }}</strong>
        </p>
      </div>
      <el-button
        :icon="Setting"
        @click="
          router.push({
            path: `/projects/${project.id}/settings`,
            query: filters.preservedQuery.value,
          })
        "
      >
        前往项目设置
      </el-button>
    </div>

    <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <div class="fi-surface p-5">
        <div class="text-xs font-medium text-slate-500">健康状态（P5 接入规则灯）</div>
        <div class="mt-2 flex items-center gap-2">
          <el-tag type="info">待 SDK 上报</el-tag>
          <span class="text-xs text-slate-400">时区 {{ project.timezone }}</span>
        </div>
      </div>

      <div class="fi-surface p-5">
        <div class="text-xs font-medium text-slate-500">功能模块数</div>
        <div class="mt-2 text-2xl font-semibold text-slate-900">{{ project.module_count }}</div>
      </div>

      <div class="fi-surface p-5">
        <div class="text-xs font-medium text-slate-500">已定义页面数</div>
        <div class="mt-2 text-2xl font-semibold text-slate-900">{{ project.page_count }}</div>
      </div>

      <div class="fi-surface p-5">
        <div class="text-xs font-medium text-slate-500">数据保留策略</div>
        <div class="mt-2 text-sm font-medium text-slate-800">
          原始 {{ project.raw_retention_days }} 天 · 诊断 {{ project.diag_retention_days }} 天
        </div>
      </div>
    </div>

    <section class="fi-surface p-6">
      <div class="mb-4 flex items-center justify-between">
        <div>
          <h3 class="text-base font-semibold text-slate-900">模块与页面结构分布</h3>
          <p class="text-xs text-slate-500">基于当前项目配置实时统计（由统一 &lt;AppChart&gt; 渲染）</p>
        </div>
      </div>
      <AppChart
        :option="structureChartOption"
        :loading="modulesQuery.isLoading.value || pagesQuery.isLoading.value"
        :empty="structureChartOption === null"
        empty-title="暂未配置模块或页面"
        empty-description="前往「项目设置 → 模块与页面管理」添加业务模块与路由映射后即可在此查看结构分布。"
      />
    </section>
  </div>
</template>
