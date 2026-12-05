import { computed, ref } from "vue";
import { defineStore } from "pinia";
import { apiClient, refreshAccessTokenSingleFlight, unwrapApiResponse } from "@/api/client";
import type { LoginRequest, TokenResponse, UserResponse } from "@/api/types";

export const useAuthStore = defineStore("auth", () => {
  const accessToken = ref<string | null>(null);
  const user = ref<UserResponse | null>(null);
  const initialized = ref(false);

  const isAuthenticated = computed(() => Boolean(accessToken.value && user.value));
  const isPlatformAdmin = computed(() => user.value?.global_role === "admin");

  function setSession(payload: TokenResponse): void {
    accessToken.value = payload.access_token;
    user.value = payload.user;
  }

  function clearSession(): void {
    accessToken.value = null;
    user.value = null;
  }

  async function bootstrap(): Promise<void> {
    if (initialized.value) {
      return;
    }
    await refreshAccessTokenSingleFlight();
    initialized.value = true;
  }

  async function login(credentials: LoginRequest): Promise<TokenResponse> {
    const res = await apiClient.POST("/api/v1/auth/login", {
      body: credentials,
    });
    const payload = unwrapApiResponse(res, "邮箱或密码错误");
    setSession(payload);
    initialized.value = true;
    return payload;
  }

  async function logout(): Promise<void> {
    try {
      await apiClient.POST("/api/v1/auth/logout");
    } finally {
      clearSession();
    }
  }

  return {
    accessToken,
    user,
    initialized,
    isAuthenticated,
    isPlatformAdmin,
    setSession,
    clearSession,
    bootstrap,
    login,
    logout,
  };
});
