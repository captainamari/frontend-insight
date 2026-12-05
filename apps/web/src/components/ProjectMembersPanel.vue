<script setup lang="ts">
import { reactive, ref } from "vue";
import { useMutation, useQuery, useQueryClient } from "@tanstack/vue-query";
import { ElMessage, type FormInstance, type FormRules } from "element-plus";
import { Plus } from "@element-plus/icons-vue";
import { apiClient, extractApiErrorMessage, unwrapApiResponse } from "@/api/client";
import type {
  AddProjectMemberRequest,
  ProjectMemberResponse,
  UpdateProjectMemberRequest,
} from "@/api/types";

const props = defineProps<{
  projectId: string;
  canManage: boolean;
}>();

const queryClient = useQueryClient();
const dialogOpen = ref(false);
const formRef = ref<FormInstance>();

const form = reactive<{
  email: string;
  role: AddProjectMemberRequest["role"];
  can_read_diagnostics: boolean;
}>({
  email: "",
  role: "viewer",
  can_read_diagnostics: false,
});

const rules: FormRules = {
  email: [
    { required: true, message: "请输入成员邮箱", trigger: "blur" },
    { type: "email", message: "请输入有效的邮箱地址", trigger: "blur" },
  ],
};

const membersQuery = useQuery({
  queryKey: ["project-members", () => props.projectId],
  queryFn: async () => {
    const res = await apiClient.GET("/api/v1/projects/{project_id}/members", {
      params: { path: { project_id: props.projectId } },
    });
    return unwrapApiResponse(res, "加载项目成员失败");
  },
});

const addMutation = useMutation({
  mutationFn: async (body: AddProjectMemberRequest) => {
    const res = await apiClient.POST("/api/v1/projects/{project_id}/members", {
      params: { path: { project_id: props.projectId } },
      body,
    });
    return unwrapApiResponse(res, "添加成员失败");
  },
  onSuccess: async () => {
    await queryClient.invalidateQueries({ queryKey: ["project-members"] });
    await queryClient.invalidateQueries({ queryKey: ["project", props.projectId] });
    ElMessage.success("项目成员已添加");
    dialogOpen.value = false;
    form.email = "";
    form.role = "viewer";
    form.can_read_diagnostics = false;
  },
  onError: (err) => {
    ElMessage.error(extractApiErrorMessage(err, "添加成员失败"));
  },
});

const updateMutation = useMutation({
  mutationFn: async (args: { userId: string; body: UpdateProjectMemberRequest }) => {
    const res = await apiClient.PATCH("/api/v1/projects/{project_id}/members/{user_id}", {
      params: { path: { project_id: props.projectId, user_id: args.userId } },
      body: args.body,
    });
    return unwrapApiResponse(res, "更新成员权限失败");
  },
  onSuccess: async () => {
    await queryClient.invalidateQueries({ queryKey: ["project-members"] });
    ElMessage.success("成员权限已更新");
  },
  onError: (err) => {
    ElMessage.error(extractApiErrorMessage(err, "更新成员权限失败"));
  },
});

const removeMutation = useMutation({
  mutationFn: async (userId: string) => {
    const res = await apiClient.DELETE("/api/v1/projects/{project_id}/members/{user_id}", {
      params: { path: { project_id: props.projectId, user_id: userId } },
    });
    unwrapApiResponse(res, "移除成员失败");
  },
  onSuccess: async () => {
    await queryClient.invalidateQueries({ queryKey: ["project-members"] });
    await queryClient.invalidateQueries({ queryKey: ["project", props.projectId] });
    ElMessage.success("成员已移除");
  },
  onError: (err) => {
    ElMessage.error(extractApiErrorMessage(err, "移除成员失败"));
  },
});

async function handleAdd(): Promise<void> {
  if (!formRef.value) return;
  const valid = await formRef.value.validate().catch(() => false);
  if (!valid) return;
  addMutation.mutate({
    email: form.email.trim(),
    role: form.role,
    can_read_diagnostics: form.can_read_diagnostics,
  });
}

function onRoleChange(row: ProjectMemberResponse, role: ProjectMemberResponse["role"]): void {
  updateMutation.mutate({ userId: row.user_id, body: { role } });
}

function onDiagChange(row: ProjectMemberResponse, value: boolean): void {
  updateMutation.mutate({ userId: row.user_id, body: { can_read_diagnostics: value } });
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <p class="text-sm text-slate-600">
        项目 owner / admin 可直接维护本项目配置与成员；viewer 默认仅只读且不可查看诊断原文。
      </p>
      <el-button
        v-if="canManage"
        type="primary"
        :icon="Plus"
        data-testid="add-member-btn"
        @click="dialogOpen = true"
      >
        添加成员
      </el-button>
    </div>

    <el-table
      v-loading="membersQuery.isLoading.value"
      :data="membersQuery.data.value ?? []"
      stripe
      empty-text="暂无项目成员"
    >
      <el-table-column prop="display_name" label="姓名" min-width="130" />
      <el-table-column prop="email" label="邮箱" min-width="200" />
      <el-table-column label="项目角色" width="160">
        <template #default="{ row }">
          <el-select
            v-if="canManage"
            :model-value="row.role"
            size="small"
            class="w-32"
            @change="(val: ProjectMemberResponse['role']) => onRoleChange(row, val)"
          >
            <el-option label="owner" value="owner" />
            <el-option label="admin" value="admin" />
            <el-option label="viewer" value="viewer" />
          </el-select>
          <el-tag v-else size="small">{{ row.role }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="查看诊断原文" width="140">
        <template #default="{ row }">
          <el-switch
            :model-value="row.can_read_diagnostics"
            :disabled="!canManage"
            @change="(val: string | number | boolean) => onDiagChange(row, Boolean(val))"
          />
        </template>
      </el-table-column>
      <el-table-column v-if="canManage" label="操作" width="100" align="right">
        <template #default="{ row }">
          <el-popconfirm title="确认从该项目移除此成员？" @confirm="removeMutation.mutate(row.user_id)">
            <template #reference>
              <el-button link type="danger">移除</el-button>
            </template>
          </el-popconfirm>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogOpen" title="添加项目成员" width="460px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-position="top">
        <el-form-item label="用户邮箱（需已存在平台账号）" prop="email">
          <el-input
            v-model="form.email"
            placeholder="member@internal.local"
            data-testid="member-email-input"
          />
        </el-form-item>
        <el-form-item label="项目角色">
          <el-select v-model="form.role" class="w-full" data-testid="member-role-select">
            <el-option label="owner（项目负责人，完整管理权限）" value="owner" />
            <el-option label="admin（项目管理员，可配模块/页面/普通成员）" value="admin" />
            <el-option label="viewer（只读成员）" value="viewer" />
          </el-select>
        </el-form-item>
        <el-form-item label="允许查看诊断原文（can_read_diagnostics）">
          <el-switch v-model="form.can_read_diagnostics" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogOpen = false">取消</el-button>
        <el-button
          type="primary"
          :loading="addMutation.isPending.value"
          data-testid="member-add-submit"
          @click="handleAdd"
        >
          确认添加
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>
