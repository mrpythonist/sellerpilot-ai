const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type User = {
  id: string;
  email: string;
  full_name: string;
  email_verified: boolean;
  created_at: string;
};

export type Organization = {
  id: string;
  name: string;
  slug: string;
  timezone: string;
  currency_code: string;
  role: string | null;
  created_at: string;
};

export type Store = {
  id: string;
  organization_id: string;
  provider: string;
  provider_store_id: string;
  name: string;
  url: string | null;
  currency_code: string;
  status: string;
  last_synced_at: string | null;
  created_at: string;
};

function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("sellerpilot_access_token");
}

export function setTokens(access: string, refresh: string) {
  window.localStorage.setItem("sellerpilot_access_token", access);
  window.localStorage.setItem("sellerpilot_refresh_token", refresh);
}

export function clearTokens() {
  window.localStorage.removeItem("sellerpilot_access_token");
  window.localStorage.removeItem("sellerpilot_refresh_token");
}

export function isLoggedIn(): boolean {
  return getToken() !== null;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    },
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = body?.error?.message || `Request failed with status ${response.status}`;
    throw new Error(message);
  }
  return body.data as T;
}

export const api = {
  register: (email: string, password: string, full_name: string) =>
    request<{ id: string }>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, full_name }),
    }),
  verifyEmail: (token: string) =>
    request<User>("/api/v1/auth/verify-email", { method: "POST", body: JSON.stringify({ token }) }),
  login: async (email: string, password: string) => {
    const data = await request<{ access_token: string; refresh_token: string; user: User }>(
      "/api/v1/auth/login",
      { method: "POST", body: JSON.stringify({ email, password }) },
    );
    setTokens(data.access_token, data.refresh_token);
    return data;
  },
  logout: async () => {
    const refresh = typeof window === "undefined" ? null : window.localStorage.getItem("sellerpilot_refresh_token");
    if (refresh) {
      await request("/api/v1/auth/logout", { method: "POST", body: JSON.stringify({ refresh_token: refresh }) }).catch(() => undefined);
    }
    clearTokens();
  },
  me: () => request<User>("/api/v1/auth/me"),
  listOrganizations: () => request<Organization[]>("/api/v1/organizations"),
  createOrganization: (name: string) =>
    request<Organization>("/api/v1/organizations", { method: "POST", body: JSON.stringify({ name }) }),
  listStores: (organizationId: string) =>
    request<Store[]>(`/api/v1/stores?organization_id=${organizationId}`),
  health: async () => {
    const response = await fetch(`${API_URL}/health`);
    return response.json();
  },
};
