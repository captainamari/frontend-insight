import createClient from "openapi-fetch";
import type { paths } from "./schema";
import type { TokenResponse } from "./types";

interface AuthBindings {
  getAccessToken: () => string | null;
  onTokenRefreshed: (payload: TokenResponse) => void;
  onAuthFailed: () => void;
}

let bindings: AuthBindings = {
  getAccessToken: () => null,
  onTokenRefreshed: () => {},
  onAuthFailed: () => {},
};

let inflightRefresh: Promise<string | null> | null = null;

export function configureApiAuth(next: AuthBindings): void {
  bindings = next;
}

/**
 * Single-flight refresh mutex: concurrent 401 responses or bootstrap calls share
 * exactly one POST /api/v1/auth/refresh request, preventing refresh-token rotation
 * race conditions from kicking active users out.
 */
export async function refreshAccessTokenSingleFlight(): Promise<string | null> {
  if (inflightRefresh) {
    return inflightRefresh;
  }

  inflightRefresh = (async () => {
    try {
      const resp = await window.fetch("/api/v1/auth/refresh", {
        method: "POST",
        credentials: "include",
      });
      if (!resp.ok) {
        bindings.onAuthFailed();
        return null;
      }
      const data = (await resp.json()) as TokenResponse;
      bindings.onTokenRefreshed(data);
      return data.access_token;
    } catch {
      bindings.onAuthFailed();
      return null;
    } finally {
      inflightRefresh = null;
    }
  })();

  return inflightRefresh;
}

function isAuthEndpoint(url: string): boolean {
  return (
    url.includes("/api/v1/auth/login") ||
    url.includes("/api/v1/auth/refresh") ||
    url.includes("/api/v1/auth/logout")
  );
}

async function authAwareFetch(input: Request): Promise<Response> {
  const retrySnapshot = input.clone();
  const headers = new Headers(input.headers);
  const currentToken = bindings.getAccessToken();
  if (currentToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${currentToken}`);
  }

  const firstRequest = new Request(input, {
    headers,
    credentials: "include",
  });
  const firstResponse = await window.fetch(firstRequest);

  if (firstResponse.status !== 401 || isAuthEndpoint(firstRequest.url)) {
    return firstResponse;
  }

  const freshToken = await refreshAccessTokenSingleFlight();
  if (!freshToken) {
    return firstResponse;
  }

  const retryHeaders = new Headers(retrySnapshot.headers);
  retryHeaders.set("Authorization", `Bearer ${freshToken}`);
  const retryRequest = new Request(retrySnapshot, {
    headers: retryHeaders,
    credentials: "include",
  });
  return window.fetch(retryRequest);
}

export const apiClient = createClient<paths>({
  baseUrl: "",
  fetch: authAwareFetch,
});

export class ApiRequestError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
  }
}

export function extractApiErrorMessage(error: unknown, fallback = "请求失败，请稍后重试"): string {
  if (error instanceof ApiRequestError) {
    return error.message;
  }
  if (error && typeof error === "object" && "detail" in error) {
    const detail = (error as { detail?: unknown }).detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0];
      if (first && typeof first === "object" && "msg" in first) {
        return String((first as { msg: unknown }).msg);
      }
    }
  }
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return fallback;
}

export function unwrapApiResponse<T>(
  result: { data?: T; error?: unknown; response: Response },
  fallbackMessage = "请求失败",
): T {
  if (result.error !== undefined || !result.response.ok) {
    throw new ApiRequestError(
      result.response.status,
      extractApiErrorMessage(result.error, fallbackMessage),
    );
  }
  return result.data as T;
}
