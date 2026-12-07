const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

const ACCESS_KEY = "stockflow_access_token";
const REFRESH_KEY = "stockflow_refresh_token";

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;

  constructor(message: string, status: number, code = "api_error", details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function getTokens() {
  if (typeof window === "undefined") return { access: null, refresh: null };
  return {
    access: localStorage.getItem(ACCESS_KEY),
    refresh: localStorage.getItem(REFRESH_KEY),
  };
}

export function setTokens(access: string, refresh: string) {
  if (typeof window === "undefined") return;
  localStorage.setItem(ACCESS_KEY, access);
  localStorage.setItem(REFRESH_KEY, refresh);
}

export function clearTokens() {
  if (typeof window === "undefined") return;
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

let refreshInFlight: Promise<string | null> | null = null;
let authExpiredListener: (() => void) | null = null;

export function onAuthExpired(listener: () => void) {
  authExpiredListener = listener;
}

async function performTokenRefresh(): Promise<string | null> {
  const { refresh } = getTokens();
  if (!refresh) return null;

  try {
    const res = await fetch(`${API_BASE}/auth/token/refresh/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh }),
    });
    if (!res.ok) {
      clearTokens();
      authExpiredListener?.();
      return null;
    }
    const data = await res.json();
    if (data.access) {
      setTokens(data.access, data.refresh || refresh);
      return data.access as string;
    }
    clearTokens();
    authExpiredListener?.();
    return null;
  } catch {
    return null;
  }
}

async function getRefreshedAccessToken(): Promise<string | null> {
  if (!refreshInFlight) {
    refreshInFlight = performTokenRefresh().finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

function extractErrorMessage(payload: unknown, fallback: string): { message: string; code: string; details: unknown } {
  if (payload && typeof payload === "object" && "error" in payload) {
    const errObj = (payload as { error: { message?: string; code?: string; details?: unknown } }).error;
    return {
      message: errObj?.message || fallback,
      code: errObj?.code || "api_error",
      details: errObj?.details,
    };
  }
  if (payload && typeof payload === "object" && "detail" in payload) {
    return {
      message: String((payload as { detail: unknown }).detail),
      code: "api_error",
      details: payload,
    };
  }
  return { message: fallback, code: "api_error", details: payload };
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { skipAuth?: boolean } = {}
): Promise<T> {
  const { skipAuth = false, headers: customHeaders, ...rest } = options;
  const { access } = getTokens();

  const headers = new Headers(customHeaders);
  if (!headers.has("Content-Type") && !(rest.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (!skipAuth && access) {
    headers.set("Authorization", `Bearer ${access}`);
  }

  let res = await fetch(`${API_BASE}${path}`, { ...rest, headers });

  if (res.status === 401 && !skipAuth) {
    const newAccess = await getRefreshedAccessToken();
    if (newAccess) {
      headers.set("Authorization", `Bearer ${newAccess}`);
      res = await fetch(`${API_BASE}${path}`, { ...rest, headers });
    }
  }

  if (res.status === 204) {
    return undefined as T;
  }

  const text = await res.text();
  let parsed: unknown = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    parsed = text;
  }

  if (!res.ok) {
    const info = extractErrorMessage(parsed, `Request failed with status ${res.status}`);
    throw new ApiError(info.message, res.status, info.code, info.details);
  }

  return parsed as T;
}
