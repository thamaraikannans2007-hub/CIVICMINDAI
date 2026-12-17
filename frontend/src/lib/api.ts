import axios, { AxiosError, AxiosRequestConfig, InternalAxiosRequestConfig } from "axios";

const ACCESS_KEY = "civicmind.access";
const REFRESH_KEY = "civicmind.refresh";

export const tokenStore = {
  get access() {
    return localStorage.getItem(ACCESS_KEY);
  },
  get refresh() {
    return localStorage.getItem(REFRESH_KEY);
  },
  set(access: string, refresh?: string) {
    localStorage.setItem(ACCESS_KEY, access);
    if (refresh) localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear() {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

export interface ApiEnvelope<T> {
  success: boolean;
  data: T;
  meta?: Record<string, unknown>;
}

export class ApiError extends Error {
  status: number;
  code: string;
  details?: unknown;

  constructor(message: string, status: number, code = "error", details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const PRODUCTION_API_BASE_URL = "https://civic-mind-ai-vohe.onrender.com";
const configuredBaseURL = (import.meta.env.VITE_API_BASE_URL || "").trim().replace(/\/+$/, "");
const configuredOrigin = (() => {
  try {
    return configuredBaseURL ? new URL(configuredBaseURL).origin : "";
  } catch {
    return "";
  }
})();
const pointsAtFrontend =
  import.meta.env.PROD && typeof window !== "undefined" && configuredOrigin === window.location.origin;
const pointsAtLocalhost = /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/i.test(configuredBaseURL);
const configuredIsHttps = configuredBaseURL.startsWith("https://");

// Vite embeds .env.production values into the static bundle. Keep a production
// fallback so a missing Render build variable can never send API calls to the SPA.
export const apiBaseURL = import.meta.env.PROD
  ? configuredOrigin && configuredIsHttps && !pointsAtFrontend && !pointsAtLocalhost
    ? configuredBaseURL
    : PRODUCTION_API_BASE_URL
  : configuredBaseURL;

export const http = axios.create({
  baseURL: apiBaseURL,
  headers: { "Content-Type": "application/json" },
  timeout: 60000,
});

http.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = tokenStore.access;
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

let refreshing: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  const refresh = tokenStore.refresh;
  if (!refresh) return null;
  try {
    const response = await axios.post(`${apiBaseURL}/api/auth/refresh/`, { refresh });
    const payload = response.data?.data ?? response.data;
    if (payload?.access) {
      tokenStore.set(payload.access, payload.refresh ?? refresh);
      return payload.access as string;
    }
    return null;
  } catch {
    tokenStore.clear();
    return null;
  }
}

http.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as (AxiosRequestConfig & { _retried?: boolean }) | undefined;
    const status = error.response?.status ?? 0;
    const isAuthCall = original?.url?.includes("/api/auth/");

    if (status === 401 && original && !original._retried && !isAuthCall) {
      original._retried = true;
      refreshing = refreshing ?? refreshAccessToken();
      const token = await refreshing;
      refreshing = null;
      if (token) {
        original.headers = { ...(original.headers || {}), Authorization: `Bearer ${token}` };
        return http.request(original);
      }
      window.dispatchEvent(new CustomEvent("civicmind:session-expired"));
    }
    return Promise.reject(error);
  },
);

function normaliseError(error: unknown): ApiError {
  if (error instanceof ApiError) return error;
  const axiosError = error as AxiosError<{ error?: { code?: string; message?: string; details?: unknown } }>;
  const body = axiosError.response?.data;
  if (body && typeof body === "object" && "error" in body && body.error) {
    return new ApiError(
      body.error.message || "Request failed",
      axiosError.response?.status ?? 0,
      body.error.code || "error",
      body.error.details,
    );
  }
  if (axiosError.code === "ECONNABORTED") {
    return new ApiError("The request timed out. Please try again.", 0, "timeout");
  }
  if (!axiosError.response) {
    return new ApiError("Cannot reach the Civic Mind AI API. Is the backend running?", 0, "network_error");
  }
  return new ApiError("Unexpected error. Please try again.", axiosError.response.status ?? 0);
}

async function unwrap<T>(promise: Promise<{ data: ApiEnvelope<T> }>): Promise<{ data: T; meta: Record<string, unknown> }> {
  try {
    const response = await promise;
    return { data: response.data.data, meta: response.data.meta ?? {} };
  } catch (error) {
    throw normaliseError(error);
  }
}

export const api = {
  get: <T>(url: string, config?: AxiosRequestConfig) => unwrap<T>(http.get(url, config)),
  post: <T>(url: string, body?: unknown, config?: AxiosRequestConfig) => unwrap<T>(http.post(url, body, config)),
  patch: <T>(url: string, body?: unknown, config?: AxiosRequestConfig) => unwrap<T>(http.patch(url, body, config)),
  delete: <T>(url: string) => unwrap<T>(http.delete(url)),
  upload: <T>(url: string, form: FormData, extraHeaders?: Record<string, string>) =>
    unwrap<T>(http.post(url, form, { headers: { "Content-Type": "multipart/form-data", ...extraHeaders } })),
};

export function absoluteMediaUrl(url: string | null | undefined): string {
  if (!url) return "";
  if (url.startsWith("http")) return url;
  return `${apiBaseURL}${url}`;
}
