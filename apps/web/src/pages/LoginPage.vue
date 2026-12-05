<script setup lang="ts">
import { reactive, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { type FormInstance, type FormRules } from "element-plus";
import { Lock, Message } from "@element-plus/icons-vue";
import { extractApiErrorMessage } from "@/api/client";
import { useAuthStore } from "@/stores/auth";

const route = useRoute();
const router = useRouter();
const authStore = useAuthStore();

const formRef = ref<FormInstance>();
const submitting = ref(false);
const errorMessage = ref("");

const form = reactive({
  email: "",
  password: "",
});

const rules: FormRules = {
  email: [
    { required: true, message: "请输入登录邮箱", trigger: "blur" },
    { type: "email", message: "请输入有效的邮箱地址", trigger: "blur" },
  ],
  password: [{ required: true, message: "请输入密码", trigger: "blur" }],
};

async function handleSubmit(): Promise<void> {
  if (!formRef.value) return;
  const valid = await formRef.value.validate().catch(() => false);
  if (!valid) return;

  submitting.value = true;
  errorMessage.value = "";
  try {
    await authStore.login({
      email: form.email.trim(),
      password: form.password,
    });
    const redirect = typeof route.query.redirect === "string" ? route.query.redirect : "/projects";
    await router.replace(redirect.startsWith("/") ? redirect : "/projects");
  } catch (err) {
    errorMessage.value = extractApiErrorMessage(err, "邮箱或密码错误");
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <div class="flex min-h-screen items-center justify-center bg-slate-100 px-4 py-12">
    <div class="fi-surface w-full max-w-md p-8">
      <div class="mb-8 flex items-center gap-3">
        <div
          class="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-700 text-base font-bold text-white"
        >
          FI
        </div>
        <div>
          <h1 class="text-xl font-semibold tracking-tight text-slate-900">Frontend Insight</h1>
          <p class="text-xs text-slate-500">私有化 Web 运营分析与前端质量观测台</p>
        </div>
      </div>

      <el-alert
        v-if="errorMessage"
        :title="errorMessage"
        type="error"
        show-icon
        :closable="false"
        class="mb-5!"
        data-testid="login-error-alert"
      />

      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        label-position="top"
        @submit.prevent="handleSubmit"
      >
        <el-form-item label="账号邮箱" prop="email">
          <el-input
            v-model="form.email"
            size="large"
            :prefix-icon="Message"
            placeholder="admin@internal.local"
            autocomplete="username"
            data-testid="login-email"
          />
        </el-form-item>

        <el-form-item label="登录密码" prop="password">
          <el-input
            v-model="form.password"
            type="password"
            size="large"
            show-password
            :prefix-icon="Lock"
            placeholder="请输入密码"
            autocomplete="current-password"
            data-testid="login-password"
            @keyup.enter="handleSubmit"
          />
        </el-form-item>

        <el-button
          type="primary"
          size="large"
          class="mt-2 w-full"
          :loading="submitting"
          native-type="submit"
          data-testid="login-submit"
        >
          登录观测台
        </el-button>
      </el-form>

      <p class="mt-6 text-center text-xs text-slate-400">
        首次部署请由运维通过 CLI 执行 <code class="text-slate-600">create-admin</code> 初始化管理员
      </p>
    </div>
  </div>
</template>
