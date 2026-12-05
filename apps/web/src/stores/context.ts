import { ref } from "vue";
import { defineStore } from "pinia";
import type { ProjectDetail } from "@/api/types";

export const useContextStore = defineStore("context", () => {
  const activeProject = ref<ProjectDetail | null>(null);

  function setActiveProject(project: ProjectDetail | null): void {
    activeProject.value = project;
  }

  return {
    activeProject,
    setActiveProject,
  };
});
