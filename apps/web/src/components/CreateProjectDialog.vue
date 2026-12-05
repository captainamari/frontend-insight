<script setup lang="ts">
import { reactive, ref } from "vue";
import { useMutation, useQueryClient } from "@tanstack/vue-query";
import { ElMessage, type FormInstance, type FormRules } from "element-plus";
import { apiClient, extractApiErrorMessage, unwrapApiResponse } from "@/api/client";
import type { CreateProjectRequest, ProjectDetail } from "@/api/types";

const visible = defineModel<boolean>({ required: true });

const emit = defineEmits<{
  created: [project: ProjectDetail];
}>();

const formRef = ref<FormInstance>();
const originsText = ref("");
const form = reactive<CreateProjectRequest>({
  app_id: "",
  name: "",
  timezone: "Asia/Shanghai",
  allowed_origins: [],
  raw_retention_days: 90,
  diag_retention_days: 14,
  diag_daily_quota_mb: 200,
  health_thresholds: {},
});

const rules: FormRules = {
  app_id: [
    { required: true, message: "请输入应用标识（appId）", trigger: "blur" },
    {
      pattern: /^[a-z0-9][a-z0-9_-]{1,63}$/,
      message: "仅支持 2-64 位小写字母、数字、- 或 _",
      trigger: "blur",
    },
  ],
  name: [{ required: true, message: "请输入项目名称", trigger: "blur" }],
  timezone: [{ required: true, message: "请输入项目时区", trigger: "blur" }],
};

const queryClient = useQueryClient();

const createMutation = useMutation({
  mutationFn: async (payload: CreateProjectRequest) => {
    const res = await apiClient.POST("/api/v1/projects", { body: payload });
    return unwrapApiResponse(res, "创建项目失败");
  },
  onSuccess: async (project) => {
    await queryClient.invalidateQueries({ queryKey: ["projects"] });
    ElMessage.success(`项目「${project.name}」创建成功`);
    resetForm();
    visible.value = false;
    emit("created", project);
  },
  onError: (err) => {
    ElMessage.error(extractApiErrorMessage(err, "创建项目失败"));
  },
});

function resetForm(): void {
  form.app_id = "";
  form.name = "";
  form.timezone = "Asia/Shanghai";
  form.raw_retention_days = 90;
  form.diag_retention_days = 14;
  form.diag_daily_quota_mb = 200;
  originsText.value = "";
  formRef.value?.clearValidate();
}

async function handleSubmit(): Promise<void> {
  if (!formRef.value) return;
  const valid = await formRef.value.validate().catch(() => false);
  if (!valid) return;

  const allowedOrigins = originsText.value
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);

  createMutation.mutate({
    ...form,
    allowed_origins: allowedOrigins,
  });
}
</script>

<template>
  <el-dialog
    v-model="visible"
    title="新建项目"
    width="540px"
    destroy-on-close
    @close="resetForm"
  >
    <el-form ref="formRef" :model="form" :rules="rules" label-position="top">
      <el-form-item label="项目名称" prop="name">
        <el-input v-model="form.name" placeholder="例如：弗物云运营后台" data-testid="project-name-input" />
      </el-form-item>

      <el-form-item label="应用标识（appId）" prop="app_id">
        <el-input
          v-model="form.app_id"
          placeholder="例如：fuwuyun-web（创建后不可修改）"
          data-testid="project-appid-input"
        />
      </el-form-item>

      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <el-form-item label="业务时区" prop="timezone">
          <el-input v-model="form.timezone" placeholder="Asia/Shanghai" />
        </el-form-item>
        <el-form-item label="原始事件保留天数">
          <el-input-number v-model="form.raw_retention_days" :min="7" :max="365" class="w-full" />
        </el-form-item>
      </div>

      <el-form-item label="允许上报 Origin 白名单（每行一个，选填）">
        <el-input
          v-model="originsText"
          type="textarea"
          :rows="3"
          placeholder="https://app.internal.example.com"
        />
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button
        type="primary"
        :loading="createMutation.isPending.value"
        data-testid="project-create-submit"
        @click="handleSubmit"
      >
        创建项目
      </el-button>
    </template>
  </el-dialog>
</template>
