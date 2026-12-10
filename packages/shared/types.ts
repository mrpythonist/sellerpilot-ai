// Shared types used by the web frontend and documented for the API.
// Money is integer minor units with a currency code, settled in v0.2.
// See docs/decisions/0002-money-minor-units.md.

export type Money = {
  amount_minor: number;
  currency_code: string;
};

export type Role = "owner" | "admin" | "manager" | "operator" | "viewer";

export type PermissionLevel = "observe" | "recommend" | "draft" | "approve" | "execute";

export type Organization = {
  id: string;
  name: string;
  slug: string;
  timezone: string;
  currency_code: string;
  role: Role | null;
  created_at: string;
};

export type Store = {
  id: string;
  organization_id: string;
  provider: "shopify" | "ebay" | "amazon" | "supplier_csv";
  provider_store_id: string;
  name: string;
  url: string | null;
  currency_code: string;
  status: "connected" | "syncing" | "error" | "needs_reconnection" | "disconnected";
  last_synced_at: string | null;
  created_at: string;
};
