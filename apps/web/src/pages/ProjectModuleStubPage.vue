<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";
import type { ProjectDetail } from "@/api/types";
import AppEmptyState from "@/components/AppEmptyState.vue";
import { useQueryFilters } from "@/composables/useQueryFilters";

defineProps<{
  project: ProjectDetail;
}>();

const route = useRoute();
const filters = useQueryFilters();

const metaInfo = computed(() => {
  const name = String(route.name ?? "");
  if (name === "project-usage") {
    return {
      title: "运营分析（P1 阶段交付）",
      description:
        "将接入核心 SDK 批写管道与 TimescaleDB 连续聚合，提供 PV/UV/VV、DAU/WAU/MAU、有效停留与 13 个月趋势分析。",
    };
  }
  if (name === "project-quality") {
    return {
      title: "质量与诊断（P2–P4 阶段交付）",
      description:
        "将提供统一多浏览器错误聚类、Web Vitals & 慢接口看板、权限隔离诊断详情抽屉与 SourceMap 源码定位。",
    };
  }
  return {
    title: "任务与漏斗（P5 阶段交付）",
    description: "将提供显式关键任务成功率/耗时分位与 2–8 步有序事件转化漏斗。",
  };
});
</script>

<template>
  <div class="fi-surface p-6">
    <div class="mb-2 flex items-center justify-between">
      <h2 class="text-lg font-semibold text-slate-900">{{ metaInfo.title }}</h2>
      <div class="flex items-center gap-2 text-xs text-slate-500">
        <el-tag size="small" effect="plain">env: {{ filters.env.value }}</el-tag>
        <el-tag size="small" effect="plain">range: {{ filters.range.value }}</el-tag>
      </div>
    </div>
    <AppEmptyState :title="metaInfo.title" :description="metaInfo.description" />
  </div>
</template>
