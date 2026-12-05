<script setup lang="ts">
import { reactive, ref } from "vue";
import { useMutation, useQuery, useQueryClient } from "@tanstack/vue-query";
import { ElMessage, type FormInstance, type FormRules } from "element-plus";
import { Plus } from "@element-plus/icons-vue";
import { apiClient, extractApiErrorMessage, unwrapApiResponse } from "@/api/client";
import type { CreateModuleRequest, ModuleResponse, UpdateModuleRequest } from "@/api/types";

const props = defineProps<{
  projectId: string;
  canManage: boolean;
}>();

const queryClient = useQueryClient();
const dialogOpen = ref(false);
const editingModule = ref<ModuleResponse | null>(null);
const formRef = ref<FormInstance>();

const form = reactive({
  module_key: "",
  name: "",
  display_order: 0,
  is_active: true,
});

const rules: FormRules = {
  module_key: [
    { required: true, message: "请输入模块键名", trigger: "blur" },
    {
      pattern: /^[a-z0-9][a-z0-9_-]{0,99}$/,
      message: "仅支持小写字母、数字、- 或 _",
      trigger: "blur",
    },
  ],
  name: [{ required: true, message: "请输入模块名称", trigger: "blur" }],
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

const saveMutation = useMutation({
  mutationFn: async () => {
    if (editingModule.value) {
      const body: UpdateModuleRequest = {
        module_key: form.module_key,
        name: form.name,
        display_order: form.display_order,
        is_active: form.is_active,
      };
      const res = await apiClient.PATCH("/api/v1/projects/{project_id}/modules/{module_id}", {
        params: { path: { project_id: props.projectId, module_id: editingModule.value.id } },
        body,
      });
      return unwrapApiResponse(res, "更新模块失败");
    }
    const body: CreateModuleRequest = {
      module_key: form.module_key,
      name: form.name,
      display_order: form.display_order,
      is_active: form.is_active,
    };
    const res = await apiClient.POST("/api/v1/projects/{project_id}/modules", {
      params: { path: { project_id: props.projectId } },
      body,
    });
    return unwrapApiResponse(res, "创建模块失败");
  },
  onSuccess: async () => {
    await queryClient.invalidateQueries({ queryKey: ["project-modules"] });
    await queryClient.invalidateQueries({ queryKey: ["project", props.projectId] });
    await queryClient.invalidateQueries({ queryKey: ["projects"] });
    ElMessage.success(editingModule.value ? "模块已更新" : "模块已创建");
    dialogOpen.value = false;
  },
  onError: (err) => {
    ElMessage.error(extractApiErrorMessage(err, "保存模块失败"));
  },
});

const deleteMutation = useMutation({
  mutationFn: async (moduleId: string) => {
    const res = await apiClient.DELETE("/api/v1/projects/{project_id}/modules/{module_id}", {
      params: { path: { project_id: props.projectId, module_id: moduleId } },
    });
    unwrapApiResponse(res, "删除模块失败");
  },
  onSuccess: async () => {
    await queryClient.invalidateQueries({ queryKey: ["project-modules"] });
    await queryClient.invalidateQueries({ queryKey: ["project-pages"] });
    await queryClient.invalidateQueries({ queryKey: ["project", props.projectId] });
    ElMessage.success("模块已删除");
  },
  onError: (err) => {
    ElMessage.error(extractApiErrorMessage(err, "删除模块失败"));
  },
});

function openCreate(): void {
  editingModule.value = null;
  form.module_key = "";
  form.name = "";
  form.display_order = (modulesQuery.data.value?.length ?? 0) + 1;
  form.is_active = true;
  dialogOpen.value = true;
}

function openEdit(row: ModuleResponse): void {
  editingModule.value = row;
  form.module_key = row.module_key;
  form.name = row.name;
  form.display_order = row.display_order;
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
      <p class="text-sm text-slate-600">按业务功能域组织页面路由，支持后续运营与质量汇总。</p>
      <el-button
        v-if="canManage"
        type="primary"
        :icon="Plus"
        data-testid="add-module-btn"
        @click="openCreate"
      >
        新建模块
      </el-button>
    </div>

    <el-table
      v-loading="modulesQuery.isLoading.value"
      :data="modulesQuery.data.value ?? []"
      stripe
      empty-text="暂未配置功能模块"
    >
      <el-table-column prop="display_order" label="排序" width="80" />
      <el-table-column prop="name" label="模块名称" min-width="160" />
      <el-table-column prop="module_key" label="模块键名" min-width="150">
        <template #default="{ row }">
          <code class="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-700">
            {{ row.module_key }}
          </code>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="row.is_active ? 'success' : 'info'" size="small">
            {{ row.is_active ? "启用" : "停用" }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column v-if="canManage" label="操作" width="160" align="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
          <el-popconfirm
            title="删除模块后，原绑定页面将变为未归类状态，确认删除？"
            @confirm="deleteMutation.mutate(row.id)"
          >
            <template #reference>
              <el-button link type="danger">删除</el-button>
            </template>
          </el-popconfirm>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog
      v-model="dialogOpen"
      :title="editingModule ? '编辑模块' : '新建模块'"
      width="460px"
      destroy-on-close
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-position="top">
        <el-form-item label="模块名称" prop="name">
          <el-input v-model="form.name" placeholder="例如：能耗总览" data-testid="module-name-input" />
        </el-form-item>
        <el-form-item label="模块键名" prop="module_key">
          <el-input
            v-model="form.module_key"
            placeholder="例如：energy-overview"
            data-testid="module-key-input"
          />
        </el-form-item>
        <div class="grid grid-cols-2 gap-4">
          <el-form-item label="展示排序">
            <el-input-number v-model="form.display_order" :min="0" :max="10000" class="w-full" />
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
          data-testid="module-save-btn"
          @click="handleSubmit"
        >
          保存
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>
