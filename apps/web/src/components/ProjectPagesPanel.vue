<script setup lang="ts">
import { reactive, ref } from "vue";
import { useMutation, useQuery, useQueryClient } from "@tanstack/vue-query";
import { ElMessage, type FormInstance, type FormRules } from "element-plus";
import { Plus } from "@element-plus/icons-vue";
import { apiClient, extractApiErrorMessage, unwrapApiResponse } from "@/api/client";
import type { CreatePageRequest, PageResponse, UpdatePageRequest } from "@/api/types";

const props = defineProps<{
  projectId: string;
  canManage: boolean;
}>();

const queryClient = useQueryClient();
const dialogOpen = ref(false);
const editingPage = ref<PageResponse | null>(null);
const formRef = ref<FormInstance>();

const form = reactive({
  page_route: "",
  name: "",
  module_id: "" as string,
  is_core: false,
  is_active: true,
});

const rules: FormRules = {
  page_route: [
    { required: true, message: "请输入页面路由", trigger: "blur" },
    {
      pattern: /^\/.*$/,
      message: "页面路由必须以 / 开头",
      trigger: "blur",
    },
  ],
  name: [{ required: true, message: "请输入页面名称", trigger: "blur" }],
};

const modulesQuery = useQuery({
  queryKey: ["project-modules", () => props.projectId],
  queryFn: async () => {
    const res = await apiClient.GET("/api/v1/projects/{project_id}/modules", {
      params: { path: { project_id: props.projectId } },
    });
    return unwrapApiResponse(res, "加载模块列表失败");
  },
});

const pagesQuery = useQuery({
  queryKey: ["project-pages", () => props.projectId],
  queryFn: async () => {
    const res = await apiClient.GET("/api/v1/projects/{project_id}/pages", {
      params: { path: { project_id: props.projectId } },
    });
    return unwrapApiResponse(res, "加载页面列表失败");
  },
});

const saveMutation = useMutation({
  mutationFn: async () => {
    if (editingPage.value) {
      const body: UpdatePageRequest = {
        page_route: form.page_route,
        name: form.name,
        module_id: form.module_id || null,
        clear_module: !form.module_id,
        is_core: form.is_core,
        is_active: form.is_active,
      };
      const res = await apiClient.PATCH("/api/v1/projects/{project_id}/pages/{page_id}", {
        params: { path: { project_id: props.projectId, page_id: editingPage.value.id } },
        body,
      });
      return unwrapApiResponse(res, "更新页面失败");
    }
    const body: CreatePageRequest = {
      page_route: form.page_route,
      name: form.name,
      module_id: form.module_id || null,
      is_core: form.is_core,
      is_active: form.is_active,
    };
    const res = await apiClient.POST("/api/v1/projects/{project_id}/pages", {
      params: { path: { project_id: props.projectId } },
      body,
    });
    return unwrapApiResponse(res, "创建页面失败");
  },
  onSuccess: async () => {
    await queryClient.invalidateQueries({ queryKey: ["project-pages"] });
    await queryClient.invalidateQueries({ queryKey: ["project", props.projectId] });
    await queryClient.invalidateQueries({ queryKey: ["projects"] });
    ElMessage.success(editingPage.value ? "页面已更新" : "页面已创建");
    dialogOpen.value = false;
  },
  onError: (err) => {
    ElMessage.error(extractApiErrorMessage(err, "保存页面失败"));
  },
});

const deleteMutation = useMutation({
  mutationFn: async (pageId: string) => {
    const res = await apiClient.DELETE("/api/v1/projects/{project_id}/pages/{page_id}", {
      params: { path: { project_id: props.projectId, page_id: pageId } },
    });
    unwrapApiResponse(res, "删除页面失败");
  },
  onSuccess: async () => {
    await queryClient.invalidateQueries({ queryKey: ["project-pages"] });
    await queryClient.invalidateQueries({ queryKey: ["project", props.projectId] });
    ElMessage.success("页面已删除");
  },
  onError: (err) => {
    ElMessage.error(extractApiErrorMessage(err, "删除页面失败"));
  },
});

function openCreate(): void {
  editingPage.value = null;
  form.page_route = "/";
  form.name = "";
  form.module_id = "";
  form.is_core = false;
  form.is_active = true;
  dialogOpen.value = true;
}

function openEdit(row: PageResponse): void {
  editingPage.value = row;
  form.page_route = row.page_route;
  form.name = row.name;
  form.module_id = row.module_id ?? "";
  form.is_core = row.is_core;
  form.is_active = row.is_active;
  dialogOpen.value = true;
}

async function handleSubmit(): Promise<void> {
  if (!formRef.value) return;
  const valid = await formRef.value.validate().catch(() => false);
  if (!valid) return;
  saveMutation.mutate();
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <p class="text-sm text-slate-600">将归一化路由映射到中文页面名称与功能模块，并标记核心页面。</p>
      <el-button
        v-if="canManage"
        type="primary"
        :icon="Plus"
        data-testid="add-page-btn"
        @click="openCreate"
      >
        新建页面
      </el-button>
    </div>

    <el-table
      v-loading="pagesQuery.isLoading.value"
      :data="pagesQuery.data.value ?? []"
      stripe
      empty-text="暂未配置页面定义"
    >
      <el-table-column prop="name" label="页面名称" min-width="150" />
      <el-table-column prop="page_route" label="归一化路由" min-width="200">
        <template #default="{ row }">
          <code class="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-700">
            {{ row.page_route }}
          </code>
        </template>
      </el-table-column>
      <el-table-column label="所属模块" min-width="140">
        <template #default="{ row }">
          <span v-if="row.module_name" class="text-slate-700">{{ row.module_name }}</span>
          <el-tag v-else type="info" size="small">未归类</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="核心页面" width="100">
        <template #default="{ row }">
          <el-tag v-if="row.is_core" type="warning" size="small">核心</el-tag>
          <span v-else class="text-xs text-slate-400">普通</span>
        </template>
      </el-table-column>
      <el-table-column v-if="canManage" label="操作" width="160" align="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
          <el-popconfirm title="确认删除该页面定义？" @confirm="deleteMutation.mutate(row.id)">
            <template #reference>
              <el-button link type="danger">删除</el-button>
            </template>
          </el-popconfirm>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog
      v-model="dialogOpen"
      :title="editingPage ? '编辑页面' : '新建页面'"
      width="480px"
      destroy-on-close
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-position="top">
        <el-form-item label="页面名称" prop="name">
          <el-input v-model="form.name" placeholder="例如：能源总览页" data-testid="page-name-input" />
        </el-form-item>
        <el-form-item label="页面路由" prop="page_route">
          <el-input
            v-model="form.page_route"
            placeholder="例如：/energy/overview"
            data-testid="page-route-input"
          />
        </el-form-item>
        <el-form-item label="归属模块">
          <el-select
            v-model="form.module_id"
            clearable
            placeholder="可选：绑定至已有模块"
            class="w-full"
            data-testid="page-module-select"
          >
            <el-option
              v-for="mod in modulesQuery.data.value ?? []"
              :key="mod.id"
              :label="mod.name"
              :value="mod.id"
            />
          </el-select>
        </el-form-item>
        <div class="grid grid-cols-2 gap-4">
          <el-form-item label="核心页面">
            <el-switch v-model="form.is_core" />
          </el-form-item>
          <el-form-item label="启用状态">
            <el-switch v-model="form.is_active" />
          </el-form-item>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="dialogOpen = false">取消</el-button>
        <el-button
          type="primary"
          :loading="saveMutation.isPending.value"
          data-testid="page-save-btn"
          @click="handleSubmit"
        >
          保存
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>
