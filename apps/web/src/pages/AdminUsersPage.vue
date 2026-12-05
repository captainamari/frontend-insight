<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/vue-query";
import { ElMessage, type FormInstance, type FormRules } from "element-plus";
import { ArrowLeft, Key, Plus, Search } from "@element-plus/icons-vue";
import { apiClient, extractApiErrorMessage, unwrapApiResponse } from "@/api/client";
import type { CreateUserRequest, UserResponse } from "@/api/types";
import { useAuthStore } from "@/stores/auth";

const router = useRouter();
const authStore = useAuthStore();
const queryClient = useQueryClient();

const searchInput = ref("");
const page = ref(1);
const pageSize = ref(20);
const createOpen = ref(false);
const resetOpen = ref(false);
const resetTarget = ref<UserResponse | null>(null);
const createFormRef = ref<FormInstance>();
const resetFormRef = ref<FormInstance>();

const createForm = reactive<CreateUserRequest>({
  email: "",
  display_name: "",
  password: "",
  global_role: "viewer",
});

const resetForm = reactive({ password: "" });

const createRules: FormRules = {
  email: [
    { required: true, message: "请输入邮箱", trigger: "blur" },
    { type: "email", message: "邮箱格式不正确", trigger: "blur" },
  ],
  display_name: [{ required: true, message: "请输入姓名", trigger: "blur" }],
  password: [
    { required: true, message: "请输入初始密码", trigger: "blur" },
    { min: 12, message: "密码长度至少 12 位", trigger: "blur" },
  ],
};

const resetRules: FormRules = {
  password: [
    { required: true, message: "请输入新密码", trigger: "blur" },
    { min: 12, message: "密码长度至少 12 位", trigger: "blur" },
  ],
};

const usersQuery = useQuery({
  queryKey: ["admin-users", searchInput, page, pageSize],
  queryFn: async () => {
    const res = await apiClient.GET("/api/v1/users", {
      params: {
        query: {
          q: searchInput.value.trim() || undefined,
          page: page.value,
          page_size: pageSize.value,
        },
      },
    });
    return unwrapApiResponse(res, "加载用户列表失败");
  },
});

const items = computed(() => usersQuery.data.value?.items ?? []);
const total = computed(() => usersQuery.data.value?.total ?? 0);

const createMutation = useMutation({
  mutationFn: async (body: CreateUserRequest) => {
    const res = await apiClient.POST("/api/v1/users", { body });
    return unwrapApiResponse(res, "创建用户失败");
  },
  onSuccess: async () => {
    await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    ElMessage.success("用户创建成功");
    createOpen.value = false;
    createForm.email = "";
    createForm.display_name = "";
    createForm.password = "";
    createForm.global_role = "viewer";
  },
  onError: (err) => {
    ElMessage.error(extractApiErrorMessage(err, "创建用户失败"));
  },
});

const toggleActiveMutation = useMutation({
  mutationFn: async (args: { userId: string; isActive: boolean }) => {
    const res = await apiClient.PATCH("/api/v1/users/{user_id}", {
      params: { path: { user_id: args.userId } },
      body: { is_active: args.isActive },
    });
    return unwrapApiResponse(res, "更新用户状态失败");
  },
  onSuccess: async () => {
    await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    ElMessage.success("用户状态已更新");
  },
  onError: (err) => {
    ElMessage.error(extractApiErrorMessage(err, "更新用户状态失败"));
  },
});

const resetPasswordMutation = useMutation({
  mutationFn: async (args: { userId: string; password: string }) => {
    const res = await apiClient.POST("/api/v1/users/{user_id}/reset-password", {
      params: { path: { user_id: args.userId } },
      body: { password: args.password },
    });
    unwrapApiResponse(res, "重置密码失败");
  },
  onSuccess: () => {
    ElMessage.success("密码已重置并吊销该用户所有现有会话");
    resetOpen.value = false;
    resetForm.password = "";
  },
  onError: (err) => {
    ElMessage.error(extractApiErrorMessage(err, "重置密码失败"));
  },
});

async function submitCreate(): Promise<void> {
  if (!createFormRef.value) return;
  const valid = await createFormRef.value.validate().catch(() => false);
  if (!valid) return;
  createMutation.mutate({ ...createForm, email: createForm.email.trim() });
}

function openReset(user: UserResponse): void {
  resetTarget.value = user;
  resetForm.password = "";
  resetOpen.value = true;
}

async function submitReset(): Promise<void> {
  if (!resetTarget.value || !resetFormRef.value) return;
  const valid = await resetFormRef.value.validate().catch(() => false);
  if (!valid) return;
  resetPasswordMutation.mutate({ userId: resetTarget.value.id, password: resetForm.password });
}
</script>

<template>
  <div class="min-h-screen bg-slate-50 px-4 py-8 sm:px-6">
    <div class="mx-auto max-w-6xl space-y-6">
      <div class="flex flex-wrap items-center justify-between gap-4">
        <div class="flex items-center gap-3">
          <el-button text :icon="ArrowLeft" @click="router.push({ name: 'projects' })">
            返回项目列表
          </el-button>
          <div>
            <h1 class="text-xl font-semibold text-slate-900">平台用户管理</h1>
            <p class="text-xs text-slate-500">创建成员账号、启用/禁用账号或重置密码</p>
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-3">
          <el-input
            v-model="searchInput"
            placeholder="搜索邮箱或姓名"
            :prefix-icon="Search"
            clearable
            class="w-56!"
            @input="page = 1"
          />
          <el-button type="primary" :icon="Plus" data-testid="admin-create-user-btn" @click="createOpen = true">
            新建用户
          </el-button>
        </div>
      </div>

      <div class="fi-surface p-5">
        <el-table v-loading="usersQuery.isLoading.value" :data="items" stripe>
          <el-table-column prop="display_name" label="姓名" min-width="140" />
          <el-table-column prop="email" label="邮箱" min-width="220" />
          <el-table-column label="平台角色" width="120">
            <template #default="{ row }">
              <el-tag :type="row.global_role === 'admin' ? 'danger' : 'info'" size="small">
                {{ row.global_role }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="120">
            <template #default="{ row }">
              <el-switch
                :model-value="row.is_active"
                :disabled="row.id === authStore.user?.id"
                @change="(val: string | number | boolean) => toggleActiveMutation.mutate({ userId: row.id, isActive: Boolean(val) })"
              />
            </template>
          </el-table-column>
          <el-table-column label="操作" width="140" align="right">
            <template #default="{ row }">
              <el-button link type="primary" :icon="Key" @click="openReset(row)">重置密码</el-button>
            </template>
          </el-table-column>
        </el-table>

        <div v-if="total > pageSize" class="mt-4 flex justify-end">
          <el-pagination
            v-model:current-page="page"
            :page-size="pageSize"
            :total="total"
            layout="total, prev, pager, next"
          />
        </div>
      </div>
    </div>

    <el-dialog v-model="createOpen" title="新建用户" width="460px" destroy-on-close>
      <el-form ref="createFormRef" :model="createForm" :rules="createRules" label-position="top">
        <el-form-item label="姓名" prop="display_name">
          <el-input v-model="createForm.display_name" data-testid="new-user-name" />
        </el-form-item>
        <el-form-item label="邮箱" prop="email">
          <el-input v-model="createForm.email" data-testid="new-user-email" />
        </el-form-item>
        <el-form-item label="初始密码（至少 12 位）" prop="password">
          <el-input v-model="createForm.password" type="password" show-password data-testid="new-user-password" />
        </el-form-item>
        <el-form-item label="平台角色">
          <el-select v-model="createForm.global_role" class="w-full">
            <el-option label="viewer（普通成员，按项目分配角色）" value="viewer" />
            <el-option label="admin（平台管理员）" value="admin" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createOpen = false">取消</el-button>
        <el-button
          type="primary"
          :loading="createMutation.isPending.value"
          data-testid="new-user-submit"
          @click="submitCreate"
        >
          创建
        </el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="resetOpen"
      :title="`重置密码：${resetTarget?.email ?? ''}`"
      width="420px"
      destroy-on-close
    >
      <el-form ref="resetFormRef" :model="resetForm" :rules="resetRules" label-position="top">
        <el-form-item label="新密码（至少 12 位）" prop="password">
          <el-input v-model="resetForm.password" type="password" show-password />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="resetOpen = false">取消</el-button>
        <el-button type="primary" :loading="resetPasswordMutation.isPending.value" @click="submitReset">
          确认重置
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>
