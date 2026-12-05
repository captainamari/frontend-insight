import { createApp } from "vue";
import { createPinia } from "pinia";
import { VueQueryPlugin } from "@tanstack/vue-query";
import ElementPlus from "element-plus";
import zhCn from "element-plus/es/locale/lang/zh-cn";
import "element-plus/dist/index.css";
import "./style.css";

import App from "./App.vue";
import router from "./router";
import { configureApiAuth } from "./api/client";
import { useAuthStore } from "./stores/auth";

const app = createApp(App);
const pinia = createPinia();

app.use(pinia);
app.use(router);
app.use(VueQueryPlugin, {
  queryClientConfig: {
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        refetchOnWindowFocus: false,
      },
    },
  },
});
app.use(ElementPlus, { locale: zhCn });

const authStore = useAuthStore(pinia);
configureApiAuth({
  getAccessToken: () => authStore.accessToken,
  onTokenRefreshed: (payload) => authStore.setSession(payload),
  onAuthFailed: () => {
    authStore.clearSession();
    if (router.currentRoute.value.name !== "login") {
      void router.replace({
        name: "login",
        query: { redirect: router.currentRoute.value.fullPath },
      });
    }
  },
});

app.mount("#app");
