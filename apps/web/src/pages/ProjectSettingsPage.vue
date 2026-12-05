<script setup lang="ts">
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import type { ProjectDetail } from "@/api/types";
import ProjectGeneralPanel from "@/components/ProjectGeneralPanel.vue";
import ProjectMembersPanel from "@/components/ProjectMembersPanel.vue";
import ProjectModulesPanel from "@/components/ProjectModulesPanel.vue";
import ProjectPagesPanel from "@/components/ProjectPagesPanel.vue";

defineProps<{
  project: ProjectDetail;
}>();

const route = useRoute();
const router = useRouter();

const validTabs = new Set(["general", "modules", "pages", "members"]);

const activeTab = computed<string>({
  get() {
    const raw = typeof route.query.tab === "string" ? route.query.tab : "general";
    return validTabs.has(raw) ? raw : "general";
  },
  set(tab: string) {
    void router.replace({
      query: {
        ...route.query,
        tab,
      },
    });
  },
});
</script>

<template>
  <div class="space-y-4">
    <div>
      <h2 class="text-xl font-semibold text-slate-900">项目设置</h2>
      <p class="mt-0.5 text-sm text-slate-500">
        管理项目基础配置、功能模块、页面路由映射及成员访问权限。
      </p>
    </div>

    <div class="fi-surface p-5">
      <el-tabs v-model="activeTab">
        <el-tab-pane label="基础设置" name="general">
          <ProjectGeneralPanel :project="project" />
        </el-tab-pane>
        <el-tab-pane label="功能模块" name="modules">
          <ProjectModulesPanel :project-id="project.id" :can-manage="project.can_manage" />
        </el-tab-pane>
        <el-tab-pane label="页面定义" name="pages">
          <ProjectPagesPanel :project-id="project.id" :can-manage="project.can_manage" />
        </el-tab-pane>
        <el-tab-pane label="成员权限" name="members">
          <ProjectMembersPanel :project-id="project.id" :can-manage="project.can_manage" />
        </el-tab-pane>
      </el-tabs>
    </div>
  </div>
</template>
