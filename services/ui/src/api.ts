/** Centralised API client with JWT handling and error envelopes. */

function apiBase(): string {
  return window.__CONFIG__?.API_BASE_URL?.replace(/\/+$/, "") ?? "";
}

let token = sessionStorage.getItem("iv_token") ?? "";

export function setToken(t: string): void {
  token = t;
  if (t) sessionStorage.setItem("iv_token", t);
  else sessionStorage.removeItem("iv_token");
}

export function getToken(): string {
  return token;
}

export function isAuthenticated(): boolean {
  return token.length > 0;
}

function headers(extra?: Record<string, string>): Record<string, string> {
  const h: Record<string, string> = { "Content-Type": "application/json", ...extra };
  if (token) h["Authorization"] = `Bearer ${token}`;
  return h;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const base = apiBase();
  if (!base) throw new ApiError(0, "no_config", "Gateway URL is unavailable.");
  const response = await fetch(`${base}${path}`, {
    method,
    headers: headers(),
    body: body != null ? JSON.stringify(body) : undefined,
  });
  if (response.status === 401) {
    setToken("");
    throw new ApiError(401, "unauthorized", "Session expired. Please sign in again.");
  }
  if (!response.ok) {
    const err = await response.json().catch(() => ({})) as Record<string, unknown>;
    throw new ApiError(
      response.status,
      String(err["code"] ?? "error"),
      String(err["detail"] ?? `Request failed (${response.status})`),
    );
  }
  if (response.status === 204) return undefined as T;
  return response.json() as T;
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body),
  put: <T>(path: string, body?: unknown) => request<T>("PUT", path, body),
  patch: <T>(path: string, body?: unknown) => request<T>("PATCH", path, body),
};
