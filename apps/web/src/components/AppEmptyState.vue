<script setup lang="ts">
withDefaults(
  defineProps<{
    title?: string;
    description?: string;
    compact?: boolean;
  }>(),
  {
    title: "暂无数据",
    description: "",
    compact: false,
  },
);
</script>

<template>
  <div
    class="flex flex-col items-center justify-center text-center"
    :class="compact ? 'py-8 px-4' : 'py-16 px-6'"
  >
    <el-empty :description="title" :image-size="compact ? 64 : 88">
      <p v-if="description" class="mb-4 max-w-md text-sm text-slate-500">
        {{ description }}
      </p>
      <slot />
    </el-empty>
  </div>
</template>
