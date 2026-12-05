<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import * as echarts from "echarts";
import type { EChartsCoreOption } from "echarts";
import AppEmptyState from "./AppEmptyState.vue";

const props = withDefaults(
  defineProps<{
    option: EChartsCoreOption | null;
    loading?: boolean;
    empty?: boolean;
    emptyTitle?: string;
    emptyDescription?: string;
    height?: string;
  }>(),
  {
    loading: false,
    empty: false,
    emptyTitle: "暂无图表数据",
    emptyDescription: "当前筛选条件下暂无可展示的数据",
    height: "280px",
  },
);

const containerRef = ref<HTMLElement | null>(null);
let chartInstance: echarts.ECharts | null = null;
let resizeObserver: ResizeObserver | null = null;

function initOrRender(): void {
  if (props.empty || !props.option || !containerRef.value) {
    return;
  }
  if (!chartInstance) {
    chartInstance = echarts.init(containerRef.value);
    resizeObserver = new ResizeObserver(() => {
      chartInstance?.resize();
    });
    resizeObserver.observe(containerRef.value);
  }
  chartInstance.setOption(props.option, true);
}

function disposeChart(): void {
  resizeObserver?.disconnect();
  resizeObserver = null;
  chartInstance?.dispose();
  chartInstance = null;
}

onMounted(() => {
  initOrRender();
});

watch(
  () => [props.option, props.empty] as const,
  async ([, isEmpty]) => {
    if (isEmpty) {
      disposeChart();
      return;
    }
    await nextTick();
    initOrRender();
  },
  { deep: true },
);

onBeforeUnmount(() => {
  disposeChart();
});
</script>

<template>
  <div v-loading="loading" class="w-full" :style="{ minHeight: height }">
    <AppEmptyState
      v-if="empty || !option"
      :title="emptyTitle"
      :description="emptyDescription"
      compact
    />
    <div v-else ref="containerRef" class="w-full" :style="{ height }" />
  </div>
</template>
