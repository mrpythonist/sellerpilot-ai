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

export type SyncRun = {
  id: string;
  organization_id: string;
  store_id: string;
  sync_type: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  records_processed: number;
  records_created: number;
  records_updated: number;
  records_failed: number;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
};

export type Capability = {
  provider: string;
  provider_version: string;
  operation: string;
  support_status: string;
  notes: string;
  verified_at: string | null;
  verified_by: string | null;
};

export type StoreDiagnostics = {
  store_id: string;
  provider: string;
  status: string;
  connected: boolean;
  has_credentials: boolean;
  token_expires_at: string | null;
  token_scopes: string;
  last_synced_at: string | null;
  last_sync: {
    id: string | null;
    sync_type: string | null;
    status: string | null;
    records_processed: number;
    records_created: number;
    records_updated: number;
    records_failed: number;
    finished_at: string | null;
  };
  last_error: string | null;
  rate_limit: { events_last_24h: number; failed_calls_today: number; total_calls_today: number };
  capabilities: Capability[];
};

export type Supplier = {
  id: string;
  organization_id: string;
  name: string;
  website: string | null;
  contact_email: string | null;
  status: string;
  created_at: string;
};

export type SupplierProduct = {
  id: string;
  organization_id: string;
  supplier_id: string;
  supplier_product_id: string;
  name: string;
  sku: string | null;
  gtin: string | null;
  price_minor: number | null;
  currency_code: string;
  stock_quantity: number | null;
  shipping_estimate_days: number | null;
  last_checked_at: string | null;
  created_at: string;
};

export type CsvImport = {
  id: string;
  organization_id: string;
  import_type: string;
  file_name: string;
  rows_total: number;
  rows_succeeded: number;
  rows_failed: number;
  status: string;
  error_summary_json: { errors: string[]; total_errors: number };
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
  createStore: (organizationId: string, provider: string, providerStoreId: string, name: string) =>
    request<Store>(`/api/v1/stores?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify({ provider, provider_store_id: providerStoreId, name }),
    }),
  connectStore: (organizationId: string, provider: string, storeId: string) =>
    request<{ provider: string; authorization_url: string; state: string; configured: boolean }>(
      `/api/v1/stores/connect/${provider}?organization_id=${organizationId}`,
      { method: "POST", body: JSON.stringify({ store_id: storeId }) },
    ),
  syncStore: (organizationId: string, storeId: string, syncType = "full") =>
    request<{ sync_run_id: string; status: string }>(
      `/api/v1/stores/${storeId}/sync?organization_id=${organizationId}&sync_type=${syncType}`,
      { method: "POST" },
    ),
  listSyncRuns: (organizationId: string, storeId: string) =>
    request<SyncRun[]>(`/api/v1/stores/${storeId}/sync-runs?organization_id=${organizationId}`),
  getDiagnostics: (organizationId: string, storeId: string) =>
    request<StoreDiagnostics>(`/api/v1/stores/${storeId}/diagnostics?organization_id=${organizationId}`),
  disconnectStore: (organizationId: string, storeId: string) =>
    request<{ disconnected: boolean; provider_revoked: boolean }>(
      `/api/v1/stores/${storeId}/disconnect?organization_id=${organizationId}`,
      { method: "POST" },
    ),
  listCapabilities: (organizationId: string) =>
    request<Capability[]>(`/api/v1/integrations/capabilities?organization_id=${organizationId}`),
  listSuppliers: (organizationId: string) =>
    request<Supplier[]>(`/api/v1/suppliers?organization_id=${organizationId}`),
  createSupplier: (organizationId: string, name: string) =>
    request<Supplier>(`/api/v1/suppliers?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify({ name }),
    }),
  listSupplierProducts: (organizationId: string, supplierId: string) =>
    request<SupplierProduct[]>(`/api/v1/suppliers/${supplierId}/products?organization_id=${organizationId}`),
  importSupplierCsv: async (organizationId: string, supplierId: string, importType: string, file: File) => {
    const token = getToken();
    const form = new FormData();
    form.append("import_type", importType);
    form.append("file", file);
    const response = await fetch(
      `${API_URL}/api/v1/suppliers/${supplierId}/import?organization_id=${organizationId}`,
      {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: form,
      },
    );
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(body?.error?.message || `Import failed with status ${response.status}`);
    }
    return body.data as CsvImport;
  },
  health: async () => {
    const response = await fetch(`${API_URL}/health`);
    return response.json();
  },
};
