<script setup lang="ts">
import { reactive, ref, watch } from "vue";
import { useMutation, useQueryClient } from "@tanstack/vue-query";
import { ElMessage, type FormInstance, type FormRules } from "element-plus";
import { apiClient, extractApiErrorMessage, unwrapApiResponse } from "@/api/client";
import type { ProjectDetail, UpdateProjectRequest } from "@/api/types";

const props = defineProps<{
  project: ProjectDetail;
}>();

const formRef = ref<FormInstance>();
const originsText = ref("");
const form = reactive({
  name: "",
  timezone: "Asia/Shanghai",
  raw_retention_days: 90,
  diag_retention_days: 14,
  diag_daily_quota_mb: 200,
  is_active: true,
});

watch(
  () => props.project,
  (proj) => {
    form.name = proj.name;
    form.timezone = proj.timezone;
    form.raw_retention_days = proj.raw_retention_days;
    form.diag_retention_days = proj.diag_retention_days;
    form.diag_daily_quota_mb = proj.diag_daily_quota_mb;
    form.is_active = proj.is_active;
    originsText.value = proj.allowed_origins.join("\n");
  },
  { immediate: true },
);

const rules: FormRules = {
  name: [{ required: true, message: "请输入项目名称", trigger: "blur" }],
  timezone: [{ required: true, message: "请输入时区", trigger: "blur" }],
};

const queryClient = useQueryClient();

const saveMutation = useMutation({
  mutationFn: async (body: UpdateProjectRequest) => {
    const res = await apiClient.PATCH("/api/v1/projects/{project_id}", {
      params: { path: { project_id: props.project.id } },
      body,
    });
    return unwrapApiResponse(res, "保存项目设置失败");
  },
  onSuccess: async () => {
    await queryClient.invalidateQueries({ queryKey: ["project", props.project.id] });
    await queryClient.invalidateQueries({ queryKey: ["projects"] });
    ElMessage.success("项目设置已保存");
  },
  onError: (err) => {
    ElMessage.error(extractApiErrorMessage(err, "保存项目设置失败"));
  },
});

async function handleSave(): Promise<void> {
  if (!props.project.can_manage || !formRef.value) return;
  const valid = await formRef.value.validate().catch(() => false);
  if (!valid) return;

  const allowedOrigins = originsText.value
    .split(/\r?\n/)
    .map((item) => item.trim())
    .filter(Boolean);

  saveMutation.mutate({
    name: form.name,
    timezone: form.timezone,
    allowed_origins: allowedOrigins,
    raw_retention_days: form.raw_retention_days,
    diag_retention_days: form.diag_retention_days,
    diag_daily_quota_mb: form.diag_daily_quota_mb,
    is_active: form.is_active,
  });
}
</script>

<template>
  <div class="max-w-2xl space-y-5">
    <el-alert
      v-if="!project.can_manage"
      type="info"
      :closable="false"
      show-icon
      title="当前账号为只读权限（viewer），仅项目 owner / admin 或平台管理员可修改设置。"
    />

    <el-form
      ref="formRef"
      :model="form"
      :rules="rules"
      :disabled="!project.can_manage"
      label-position="top"
    >
      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <el-form-item label="应用标识（appId）">
          <el-input :model-value="project.app_id" disabled />
        </el-form-item>
        <el-form-item label="项目名称" prop="name">
          <el-input v-model="form.name" data-testid="settings-project-name" />
        </el-form-item>
      </div>

      <div class="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <el-form-item label="业务时区" prop="timezone">
          <el-input v-model="form.timezone" />
        </el-form-item>
        <el-form-item label="原始数据保留（天）">
          <el-input-number v-model="form.raw_retention_days" :min="7" :max="365" class="w-full" />
        </el-form-item>
        <el-form-item label="诊断原文保留（天）">
          <el-input-number v-model="form.diag_retention_days" :min="1" :max="90" class="w-full" />
        </el-form-item>
      </div>

      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <el-form-item label="诊断每日容量配额（MiB）">
          <el-input-number
            v-model="form.diag_daily_quota_mb"
            :min="10"
            :max="5000"
            class="w-full"
          />
        </el-form-item>
        <el-form-item label="项目状态">
          <el-switch v-model="form.is_active" active-text="启用" inactive-text="停用" />
        </el-form-item>
      </div>

      <el-form-item label="Origin 白名单（每行一个）">
        <el-input
          v-model="originsText"
          type="textarea"
          :rows="4"
          placeholder="https://app.internal.example.com"
        />
      </el-form-item>

      <div v-if="project.can_manage" class="pt-2">
        <el-button
          type="primary"
          :loading="saveMutation.isPending.value"
          data-testid="settings-general-save"
          @click="handleSave"
        >
          保存设置
        </el-button>
      </div>
    </el-form>
  </div>
</template>
