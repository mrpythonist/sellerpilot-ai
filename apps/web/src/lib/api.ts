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

export type Product = {
  id: string;
  organization_id: string;
  sku: string | null;
  name: string;
  description: string | null;
  brand: string | null;
  gtin: string | null;
  category: string | null;
  image_url: string | null;
  status: string;
  created_at: string;
};

export type ProductVariant = {
  id: string;
  sku: string | null;
  name: string;
  gtin: string | null;
  attributes: Record<string, string>;
  price_minor: number | null;
  currency_code: string;
  status: string;
};

export type ProductImage = {
  id: string;
  url: string | null;
  file_name: string | null;
  average_hash: string | null;
  source: string;
  position: number;
  is_primary: boolean;
};

export type ProductHistoryRow = {
  field_name: string;
  old_value: string | null;
  new_value: string | null;
  source: string;
  created_at: string;
};

export type ProductDetail = Product & {
  variants: ProductVariant[];
  images: ProductImage[];
  marketplace_mappings: { store_id: string; provider_product_id: string }[];
  supplier_mappings: { supplier_id: string; supplier_product_id: string; match_type: string; match_confidence: number }[];
  history: ProductHistoryRow[];
  inventory: {
    store_id: string;
    quantity_on_hand: number;
    quantity_reserved: number;
    quantity_available: number;
    last_synced_at: string | null;
  }[];
};

export type DuplicateCandidate = {
  product_id: string;
  name: string;
  sku: string | null;
  gtin: string | null;
  reason: string;
  score: number;
};

export type SupplierMatch = {
  supplier_id: string;
  supplier_product_id: string;
  supplier_product_name: string;
  match_type: string;
  match_confidence: number;
  price_minor: number | null;
  currency_code: string;
  stock_quantity: number | null;
  shipping_estimate_days: number | null;
  source: string;
};

export type ResearchResult = {
  id: string;
  product_id: string;
  research_run_id: string | null;
  demand_score: number | null;
  sales_velocity: number | null;
  trend_momentum: number | null;
  competition_score: number | null;
  supplier_match_score: number | null;
  profitability_score: number | null;
  risk_score: number | null;
  confidence_score: number;
  total_score: number | null;
  dimension_scores: Record<string, number | null>;
  evidence: Record<string, string | number | null>;
  missing_data: string[];
  data_sources: Record<string, string>;
  created_at: string;
};

export type Ranking = {
  rank: number;
  product_id: string;
  product_name: string | null;
  product_sku: string | null;
  total_score: number | null;
  confidence_score: number;
  dimension_scores: Record<string, number | null>;
  research_run_id: string | null;
};

export type CategoryTrend = {
  category: string;
  products: number;
  listings: number;
  units_sold_30d: number;
  units_sold_7d: number;
  units_sold_prior_7d: number;
  trend_momentum: number | null;
  median_price_minor: number | null;
  data_available: boolean;
};

export type ProfitCalculation = {
  id: string;
  product_id: string;
  store_id: string | null;
  supplier_id: string | null;
  selling_price_minor: number;
  currency_code: string;
  inputs: Record<string, number | null>;
  assumptions: string[];
  formula_version: string;
  gross_profit_minor: number;
  net_contribution_minor: number;
  total_cost_minor: number;
  margin_bps: number | null;
  margin_percent: number | null;
  roi_bps: number | null;
  roi_percent: number | null;
  break_even_price_minor: number | null;
  minimum_selling_price_minor: number | null;
  calculated_by: string;
  calculated_at: string;
};

export type FeeRule = {
  id: string;
  provider: string;
  fee_type: string;
  name: string;
  percent_bps: number;
  flat_minor: number;
  currency_code: string;
  category: string | null;
  active: boolean;
};

export type InventoryLevelRow = {
  store_id: string;
  product_id: string;
  product_name: string | null;
  product_sku: string | null;
  quantity_on_hand: number;
  quantity_reserved: number;
  quantity_available: number;
  velocity_per_day: number | null;
  days_of_inventory: number | null;
  lead_time_days: number;
  recommended_quantity: number;
  reorder_reason: string | null;
  alerts: string[];
  last_synced_at: string | null;
};

export type InventoryDashboard = {
  levels: InventoryLevelRow[];
  totals: { products: number; units_on_hand: number; units_available: number; stockouts: number; overstocked: number };
};

export type InventoryAlert = {
  id: string;
  store_id: string | null;
  product_id: string;
  alert_type: string;
  severity: string;
  detail: string;
  quantity_on_hand: number | null;
  days_of_inventory: number | null;
  status: string;
  created_at: string;
};

export type ReorderRecommendation = {
  id: string;
  store_id: string | null;
  product_id: string;
  supplier_id: string | null;
  recommended_quantity: number;
  velocity_per_day: number | null;
  days_of_inventory: number | null;
  lead_time_days: number;
  safety_days: number;
  reason: string;
  status: string;
  created_at: string;
};

export type SupplierAlert = {
  id: string;
  supplier_product_id: string;
  alert_type: string;
  old_value: string | null;
  new_value: string | null;
  detail: string;
  status: string;
  created_at: string;
};

export type SupplierReliability = {
  score: number | null;
  reason: string | null;
  components: Record<string, number>;
  records_count: number;
  calculated_at: string | null;
  discontinued_candidates?: number;
};

export type Agent = {
  name: string;
  version: string;
  kind: string;
  description: string;
  default_permission: string;
  allowed_tools: string[];
  enabled: boolean;
  permission_level: string;
  schedule: string | null;
  model: string;
  token_budget: number;
  timeout_seconds: number;
  retry_limit: number;
  settings: Record<string, unknown>;
  last_run: AgentRun | null;
};

export type AgentRun = {
  id: string;
  agent_id: string;
  trigger: string;
  status: string;
  correlation_id: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  tokens_used: number;
  duration_ms: number | null;
  error_code: string | null;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
};

export type AgentStep = {
  id: string;
  step_name: string;
  status: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  duration_ms: number | null;
  created_at: string;
};

export type AgentToolCall = {
  id: string;
  tool_name: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  duration_ms: number | null;
  tokens_used: number;
  created_at: string;
};

export type Decision = {
  id: string;
  agent_run_id: string | null;
  trigger: string;
  analysis: string;
  recommendation: string;
  confidence: number;
  confidence_reason: string;
  estimated_financial_impact_minor: number | null;
  financial_impact_calculable: boolean;
  risk_assessment: string;
  required_permission: string;
  execution_status: string;
  verification_result: string | null;
  evidence: Record<string, unknown>;
  data_sources: Record<string, unknown>;
  created_at: string;
};

export type Approval = {
  id: string;
  agent_run_id: string | null;
  decision_id: string | null;
  action_type: string;
  action_payload: Record<string, unknown>;
  requested_by: string;
  requested_at: string;
  status: string;
  decided_by_user_id: string | null;
  decided_at: string | null;
  decision_reason: string | null;
};

export type ExecutionHistoryRow = {
  id: string;
  agent_run_id: string | null;
  decision_id: string | null;
  approval_id: string | null;
  action_type: string;
  status: string;
  result: Record<string, unknown>;
  verified: boolean;
  verified_at: string | null;
  created_at: string;
};

export type WorkflowStep = {
  id: string;
  step_name: string;
  agent_name: string | null;
  agent_run_id: string | null;
  status: string;
  input_json: Record<string, unknown>;
  output_json: Record<string, unknown>;
  duration_ms: number | null;
  error_message: string | null;
};

export type WorkflowRun = {
  id: string;
  organization_id: string;
  workflow_name: string;
  trigger: string;
  status: string;
  correlation_id: string;
  event_id: string | null;
  input_json: Record<string, unknown>;
  output_json: Record<string, unknown>;
  decision_id: string | null;
  error_code: string | null;
  error_message: string | null;
  started_at: string;
  finished_at: string | null;
  steps: WorkflowStep[];
};

export type AutomationRule = {
  id: string;
  organization_id: string;
  name: string;
  trigger_type: string;
  enabled: boolean;
  priority: number;
  condition_json: Record<string, unknown>;
  action_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type AutomationEvent = {
  id: string;
  organization_id: string;
  event_type: string;
  source_type: string;
  source_id: string | null;
  payload_json: Record<string, unknown>;
  status: string;
  processed_at: string | null;
  error_message: string | null;
  created_at: string;
};

export type AutomationSettings = {
  id: string;
  organization_id: string;
  enabled: boolean;
  auto_execute_limit_minor: number;
  notify_on_decision: boolean;
  updated_at: string;
};

export type PurchaseOrderItem = {
  id: string;
  product_id: string;
  variant_id: string | null;
  quantity: number;
  unit_cost_minor: number;
  total_minor: number;
};

export type PurchaseOrder = {
  id: string;
  organization_id: string;
  supplier_id: string;
  supplier_name: string | null;
  store_id: string | null;
  status: string;
  total_minor: number;
  currency_code: string;
  approval_id: string | null;
  decision_id: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
  items: PurchaseOrderItem[];
};

export function formatMoney(minor: number | null | undefined, currencyCode = "USD"): string {
  if (minor === null || minor === undefined) return "n/a";
  return `${(minor / 100).toFixed(2)} ${currencyCode}`;
}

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

async function requestFull<T>(path: string, options: RequestInit = {}): Promise<T> {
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
  return body as T;
}

async function uploadCsv<T>(path: string, importType: string, file: File, extra: Record<string, string> = {}): Promise<T> {
  const token = getToken();
  const form = new FormData();
  form.append("import_type", importType);
  for (const [key, value] of Object.entries(extra)) {
    form.append(key, value);
  }
  form.append("file", file);
  const response = await fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: form,
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body?.error?.message || `Import failed with status ${response.status}`);
  }
  return body.data as T;
}

export type Plan = {
  id: string;
  name: string;
  description: string;
  limits: Record<string, number>;
  price_minor: number | null;
  currency_code: string | null;
  stripe_price_id: string | null;
};

export type SubscriptionInfo = {
  subscription: {
    id: string;
    plan: string;
    status: string;
    provider_mode: string;
    stripe_customer_id: string | null;
    stripe_subscription_id: string | null;
    currency_code: string;
    current_period_start: string | null;
    current_period_end: string | null;
    cancel_at_period_end: boolean;
    canceled_at: string | null;
    pending_plan: string | null;
    pending_plan_effective_at: string | null;
    created_at: string;
  } | null;
  plan: Plan;
  note: string | null;
};

export type UsageMetrics = {
  organization_id: string;
  plan: string;
  subscription_status: string;
  subscription_provider_mode: string | null;
  period: string;
  period_start: string;
  period_end: string;
  token_source: string;
  token_note: string;
  metrics: Record<
    string,
    { used: number | null; limit: number | null; unlimited: boolean; over: boolean; available: boolean; reason: string | null }
  >;
};

export type Invoice = {
  id: string;
  number: string;
  subscription_id: string | null;
  status: string;
  amount_due_minor: number;
  amount_paid_minor: number;
  currency_code: string;
  period_start: string | null;
  period_end: string | null;
  stripe_invoice_id: string | null;
  provider_mode: string;
  lines: { description: string; amount_minor: number; used?: number; limit?: number | null; note?: string }[];
  due_at: string | null;
  paid_at: string | null;
  created_at: string;
};

export type PaymentAttempt = {
  id: string;
  invoice_id: string | null;
  subscription_id: string | null;
  status: string;
  provider: string;
  provider_ref: string | null;
  failure_code: string | null;
  failure_message: string | null;
  amount_minor: number;
  currency_code: string;
  payment_method: string | null;
  attempted_at: string;
};

export type AppNotification = {
  id: string;
  notification_type: string;
  severity: string;
  title: string;
  body: string;
  related_type: string | null;
  related_id: string | null;
  status: string;
  created_at: string;
  read_at: string | null;
  deliveries: { channel: string; status: string; provider_ref: string | null; error_message: string | null; attempted_at: string; delivered_at: string | null }[];
};

export type NotificationPreferences = {
  email_enabled: boolean;
  in_app_enabled: boolean;
  daily_summary: boolean;
  weekly_report: boolean;
  critical_alerts: boolean;
  categories: Record<string, boolean>;
};

export type ReportItem = {
  id: string;
  report_type: string;
  period_start: string | null;
  period_end: string | null;
  status: string;
  summary: Record<string, unknown>;
  generated_by: string;
  created_at: string;
};

export type AnalyticsSection = {
  available: boolean;
  reason: string | null;
  data: Record<string, unknown>;
};

export type AnalyticsOverview = {
  organization_id: string;
  period_days: number;
  period_start: string;
  period_end: string;
  store_performance: AnalyticsSection;
  product_performance: AnalyticsSection;
  profit_analytics: AnalyticsSection;
  inventory_analytics: AnalyticsSection;
  supplier_analytics: AnalyticsSection;
  competitor_analytics: AnalyticsSection;
  order_exception_analytics: AnalyticsSection;
  customer_support_analytics: AnalyticsSection;
  agent_productivity: AnalyticsSection;
  financial_impact: AnalyticsSection;
};

export type Forecast = {
  id: string;
  product_id: string | null;
  supplier_id: string | null;
  kind: string;
  method: string;
  horizon_days: number;
  inputs: Record<string, unknown>;
  forecast_value: number | null;
  lower_bound: number | null;
  upper_bound: number | null;
  confidence: number | null;
  status: string;
  reason: string | null;
  created_at: string;
};

export type AdvancedAlert = {
  id: string;
  kind: string;
  severity: string;
  status: string;
  title: string;
  detail: string;
  related_type: string | null;
  related_id: string | null;
  method: string | null;
  inputs: Record<string, unknown>;
  created_at: string;
  resolved_at: string | null;
};

export type AgentPlan = {
  id: string;
  name: string;
  description: string | null;
  steps: { name: string; workflow: string; depends_on?: string[]; inputs?: Record<string, unknown> }[];
  output: Record<string, unknown>;
  status: string;
  created_by: string | null;
  created_at: string;
  updated_at: string;
};

export type SupplierSwitchRequest = {
  id: string;
  product_id: string;
  from_supplier_id: string | null;
  to_supplier_id: string;
  from_supplier_product_id: string | null;
  to_supplier_product_id: string;
  reason: string;
  decision_id: string | null;
  approval_id: string | null;
  status: string;
  created_by: string | null;
  created_at: string;
  updated_at: string;
};

export function formatMinor(minor: number | null | undefined, currencyCode = "USD"): string {
  if (minor === null || minor === undefined) return "Unavailable";
  return `${(minor / 100).toFixed(2)} ${currencyCode}`;
}

export type PublicPlan = {
  id: string;
  name: string;
  description: string;
  limits: Record<string, number>;
  price_minor: number | null;
  price_status: string;
  price_note: string;
};

export type OnboardingStep = {
  name: string;
  status: string;
  detail: string;
};

export type OnboardingProgress = {
  organization_id: string;
  current_step: string;
  completed_at: string | null;
  steps: OnboardingStep[];
};

export type LaunchMetrics = {
  generated_at: string;
  source: string;
  stores: number;
  products: number;
  orders: number;
  agent_runs_total: number;
  agent_runs_completed: number;
  agent_runs_failed: number;
  agent_runs_waiting_approval: number;
  tokens_used_total: number;
  tokens_source: string;
  decisions_total: number;
  decisions_verified: number;
  approvals_pending: number;
  inventory_alerts_open: number;
  sync_runs_failed_24h: number;
  error_log_events_24h: number;
  subscriptions: number;
  error_tracking_provider: string;
};

export type SupportRequestReply = {
  id: string;
  user_id: string;
  body: string;
  is_staff: boolean;
  created_at: string | null;
};

export type SupportRequest = {
  id: string;
  organization_id: string;
  user_id: string;
  subject: string;
  category: string;
  priority: string;
  status: string;
  body: string;
  created_at: string | null;
  updated_at: string | null;
  replies: SupportRequestReply[];
};

export type AlertRule = {
  id: string;
  name: string;
  metric: string;
  threshold: number;
  severity: string;
  channel: string;
  enabled: boolean;
  last_triggered_at: string | null;
};

export type BetaReadinessSummary = {
  generated_at: string;
  source: string;
  model_source: string;
  agent_runs: { total: number; completed: number; failed: number; waiting_approval: number; success_rate: number | null; failure_rate: number | null };
  decisions: { total: number; average_confidence: number | null; low_confidence_below_0_5: number; verified: number; failed: number; verification_rate: number | null };
  approvals: { total: number; approved: number; rejected: number; pending: number; approval_rate: number | null };
  ai_costs: { tokens_used_total: number; provider: string; note: string };
  stores: { total: number; real_synchronised: number; note: string };
  operational_failures: { total: number; failed_agent_runs: number; failed_syncs: number; error_log_events: number; items: { type: string; id: string; status?: string; agent?: string; error_code?: string | null; error_message?: string | null }[] };
  open_gaps: string[];
  verdict: string;
  verdict_reason: string;
};


export type Team = {
  id: string;
  name: string;
  description: string;
  member_count: number;
  created_at: string;
};

export type CustomRole = {
  id: string;
  name: string;
  description: string;
  permission_keys: string[];
  created_at: string;
};

export type ReadinessCondition = {
  id: string;
  description: string;
  owner?: string;
};

export type Readiness = {
  verdict: string;
  verdict_text: string;
  generated_at: string;
  open_conditions: ReadinessCondition[];
  closed_conditions: ReadinessCondition[];
  open_count: number;
  closed_count: number;
  reason: string;
  monitoring_operational: boolean;
  monitoring_note: string;
  latest_stored_review: { id: string; verdict: string; created_at: string; notes: string } | null;
};

export type AiBudget = {
  monthly_token_budget: number;
  tokens_used_this_month: number;
  tokens_remaining: number;
  per_run_token_cap: number;
  preferred_model: string;
  fallback_model: string;
  monthly_spend_cap_minor: number | null;
  estimated_spend_minor: number | null;
  estimated_spend_note: string;
  provider: string;
  over_token_budget: boolean;
  over_spend_cap: boolean;
  allowed: boolean;
  enforce_budget: boolean;
};

export type OrganizationSettings = {
  default_currency_code: string | null;
  default_timezone: string | null;
  default_language: string | null;
  support_email: string | null;
  notification_email: string | null;
  weekly_report_day: string | null;
  updated_at: string;
};

export type SlaPolicy = {
  category: string;
  first_response_minutes: number;
  resolution_minutes: number;
};

export type SlaBreach = {
  request_id: string;
  category: string;
  status: string;
  age_minutes: number;
  first_response_target_minutes: number;
  breach: string;
};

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
  listProducts: (organizationId: string, params: Record<string, string> = {}) => {
    const query = new URLSearchParams({ organization_id: organizationId, ...params }).toString();
    return requestFull<{ data: Product[]; total: number }>(`/api/v1/products?${query}`);
  },
  getProduct: (organizationId: string, productId: string) =>
    request<ProductDetail>(`/api/v1/products/${productId}?organization_id=${organizationId}`),
  createProduct: (organizationId: string, payload: { name: string; sku?: string; brand?: string; gtin?: string; category?: string; description?: string }) =>
    request<Product>(`/api/v1/products?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listDuplicates: (organizationId: string, productId: string) =>
    request<DuplicateCandidate[]>(`/api/v1/products/${productId}/duplicates?organization_id=${organizationId}`),
  mergeProduct: (organizationId: string, productId: string, duplicateProductId: string) =>
    request<{ merged: boolean }>(`/api/v1/products/${productId}/merge?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify({ duplicate_product_id: duplicateProductId }),
    }),
  createVariant: (organizationId: string, productId: string, payload: { name: string; sku?: string; price_minor?: number }) =>
    request<ProductVariant>(`/api/v1/products/${productId}/variants?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  addProductImage: (organizationId: string, productId: string, url: string) =>
    request<{ id: string; url: string | null; average_hash: string | null; source: string }>(
      `/api/v1/products/${productId}/images?organization_id=${organizationId}`,
      { method: "POST", body: JSON.stringify({ url }) },
    ),
  uploadProductImage: async (organizationId: string, productId: string, file: File) => {
    const token = getToken();
    const form = new FormData();
    form.append("file", file);
    const response = await fetch(`${API_URL}/api/v1/products/${productId}/images/upload?organization_id=${organizationId}`, {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: form,
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(body?.error?.message || `Upload failed with status ${response.status}`);
    }
    return body.data as { id: string; file_name: string; average_hash: string | null; hashable: boolean };
  },
  listSupplierMatches: (organizationId: string, productId: string) =>
    request<SupplierMatch[]>(`/api/v1/products/${productId}/supplier-matches?organization_id=${organizationId}`),
  importProductCsv: (organizationId: string, importType: string, file: File, storeId?: string) =>
    uploadCsv<CsvImport>(
      `/api/v1/products/import?organization_id=${organizationId}`,
      importType,
      file,
      storeId ? { store_id: storeId } : {},
    ),
  startResearchRun: (organizationId: string) =>
    request<{ id: string; status: string; results_count: number }>(`/api/v1/research/runs?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  listResearchResults: (organizationId: string) =>
    requestFull<{ data: ResearchResult[]; total: number }>(`/api/v1/research/results?organization_id=${organizationId}`),
  listRankings: (organizationId: string) =>
    requestFull<{ data: Ranking[]; total: number }>(`/api/v1/research/rankings?organization_id=${organizationId}`),
  listTrends: (organizationId: string) =>
    requestFull<{ data: CategoryTrend[]; note: string }>(`/api/v1/research/trends?organization_id=${organizationId}`),
  calculateProfit: (organizationId: string, payload: Record<string, number | string | null>) =>
    request<ProfitCalculation>(`/api/v1/profit/calculate?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  profitHistory: (organizationId: string, productId?: string) => {
    const query = new URLSearchParams({ organization_id: organizationId });
    if (productId) query.set("product_id", productId);
    return requestFull<{ data: ProfitCalculation[]; total: number }>(`/api/v1/profit/history?${query.toString()}`);
  },
  listFeeRules: (organizationId: string) =>
    request<FeeRule[]>(`/api/v1/profit/fee-rules?organization_id=${organizationId}`),
  createFeeRule: (organizationId: string, payload: { provider: string; fee_type: string; name: string; percent_bps: number; flat_minor: number }) =>
    request<FeeRule>(`/api/v1/profit/fee-rules?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getTaxConfig: (organizationId: string) =>
    request<{ rate_bps: number; applies_to: string; configured: boolean }>(
      `/api/v1/profit/tax-config?organization_id=${organizationId}`,
    ),
  setTaxConfig: (organizationId: string, rateBps: number) =>
    request<{ rate_bps: number; applies_to: string; configured: boolean }>(
      `/api/v1/profit/tax-config?organization_id=${organizationId}`,
      { method: "PUT", body: JSON.stringify({ rate_bps: rateBps }) },
    ),
  createCurrencyRate: (organizationId: string, fromCurrency: string, toCurrency: string, rate: string) =>
    request<{ id: string; rate: string }>(`/api/v1/profit/currency-rates?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify({ from_currency: fromCurrency, to_currency: toCurrency, rate }),
    }),
  convertCurrency: (organizationId: string, amountMinor: number, fromCurrency: string, toCurrency: string) =>
    request<{ amount_minor: number; currency_code: string; rate: string; source?: string }>(
      `/api/v1/profit/convert?organization_id=${organizationId}&amount_minor=${amountMinor}&from_currency=${fromCurrency}&to_currency=${toCurrency}`,
      { method: "POST" },
    ),
  inventoryDashboard: (organizationId: string) =>
    request<InventoryDashboard>(`/api/v1/inventory?organization_id=${organizationId}`),
  listInventoryAlerts: (organizationId: string) =>
    request<InventoryAlert[]>(`/api/v1/inventory/alerts?organization_id=${organizationId}`),
  resolveInventoryAlert: (organizationId: string, alertId: string) =>
    request<{ id: string; status: string }>(`/api/v1/inventory/alerts/${alertId}/resolve?organization_id=${organizationId}`, {
      method: "POST",
    }),
  recomputeInventory: (organizationId: string) =>
    requestFull<{ alerts_created: number; alerts_resolved: number; recommendations_created: number }>(
      `/api/v1/inventory/recompute?organization_id=${organizationId}`,
      { method: "POST" },
    ),
  listReorderRecommendations: (organizationId: string) =>
    request<ReorderRecommendation[]>(`/api/v1/inventory/reorder-recommendations?organization_id=${organizationId}`),
  requestReorderRecommendations: (organizationId: string) =>
    requestFull<{ alerts_created: number; alerts_resolved: number; recommendations_created: number }>(
      `/api/v1/inventory/reorder-recommendations?organization_id=${organizationId}`,
      { method: "POST" },
    ),
  getSupplierReliability: (organizationId: string, supplierId: string) =>
    request<SupplierReliability>(`/api/v1/suppliers/${supplierId}/reliability?organization_id=${organizationId}`),
  refreshSupplierReliability: (organizationId: string, supplierId: string) =>
    request<SupplierReliability>(`/api/v1/suppliers/${supplierId}/reliability?organization_id=${organizationId}`, {
      method: "POST",
    }),
  listSupplierAlerts: (organizationId: string, supplierId: string) =>
    request<SupplierAlert[]>(`/api/v1/suppliers/${supplierId}/alerts?organization_id=${organizationId}`),
  listAgents: (organizationId: string) =>
    request<Agent[]>(`/api/v1/agents?organization_id=${organizationId}`),
  updateAgentConfig: (organizationId: string, agentName: string, payload: Record<string, unknown>) =>
    request<Agent>(`/api/v1/agents/${agentName}/config?organization_id=${organizationId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  startAgentRun: (organizationId: string, agentName: string, inputs: Record<string, unknown> = {}) =>
    request<AgentRun>(`/api/v1/agents/${agentName}/runs?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify({ inputs }),
    }),
  listAgentRuns: (organizationId: string, agentId?: string) => {
    const query = new URLSearchParams({ organization_id: organizationId });
    if (agentId) query.set("agent_id", agentId);
    return request<AgentRun[]>(`/api/v1/agents/runs?${query.toString()}`);
  },
  getAgentRun: (organizationId: string, runId: string) =>
    request<AgentRun>(`/api/v1/agents/runs/${runId}?organization_id=${organizationId}`),
  listAgentRunSteps: (organizationId: string, runId: string) =>
    request<AgentStep[]>(`/api/v1/agents/runs/${runId}/steps?organization_id=${organizationId}`),
  listAgentRunToolCalls: (organizationId: string, runId: string) =>
    request<AgentToolCall[]>(`/api/v1/agents/runs/${runId}/tool-calls?organization_id=${organizationId}`),
  listAgentRunDecisions: (organizationId: string, runId: string) =>
    request<Decision[]>(`/api/v1/agents/runs/${runId}/decisions?organization_id=${organizationId}`),
  retryAgentRun: (organizationId: string, runId: string) =>
    request<AgentRun>(`/api/v1/agents/runs/${runId}/retry?organization_id=${organizationId}`, {
      method: "POST",
    }),
  listApprovals: (organizationId: string, status?: string) => {
    const query = new URLSearchParams({ organization_id: organizationId });
    if (status) query.set("status", status);
    return request<Approval[]>(`/api/v1/approvals?${query.toString()}`);
  },
  decideApproval: (organizationId: string, approvalId: string, decision: "approve" | "reject", reason?: string) =>
    request<{ approval: Approval; run: AgentRun }>(
      `/api/v1/approvals/${approvalId}/${decision}?organization_id=${organizationId}`,
      { method: "POST", body: JSON.stringify({ reason: reason || null }) },
    ),
  listDecisions: (organizationId: string) =>
    request<Decision[]>(`/api/v1/decisions?organization_id=${organizationId}`),
  listExecutionHistory: (organizationId: string) =>
    request<ExecutionHistoryRow[]>(`/api/v1/executions?organization_id=${organizationId}`),
  listWorkflows: (organizationId: string) =>
    request<{ data: WorkflowRun[]; workflows: Record<string, string> }>(
      `/api/v1/automation/workflows?organization_id=${organizationId}`,
    ),
  getWorkflow: (organizationId: string, runId: string) =>
    request<WorkflowRun>(`/api/v1/automation/workflows/${runId}?organization_id=${organizationId}`),
  runWorkflow: (organizationId: string, workflowName: string, inputs: Record<string, unknown> = {}) =>
    request<WorkflowRun>(`/api/v1/automation/workflows/run?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify({ workflow_name: workflowName, inputs }),
    }),
  cancelWorkflow: (organizationId: string, runId: string) =>
    request<WorkflowRun>(`/api/v1/automation/workflows/${runId}/cancel?organization_id=${organizationId}`, {
      method: "POST",
    }),
  verifyWorkflow: (organizationId: string, runId: string) =>
    request<Record<string, unknown>>(
      `/api/v1/automation/workflows/${runId}/verify?organization_id=${organizationId}`,
    ),
  listAutomationRules: (organizationId: string) =>
    request<AutomationRule[]>(`/api/v1/automation/rules?organization_id=${organizationId}`),
  createAutomationRule: (
    organizationId: string,
    rule: { name: string; trigger_type: string; condition_json: Record<string, unknown>; action_json: Record<string, unknown> },
  ) =>
    request<AutomationRule>(`/api/v1/automation/rules?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify(rule),
    }),
  updateAutomationRule: (organizationId: string, ruleId: string, updates: Record<string, unknown>) =>
    request<AutomationRule>(`/api/v1/automation/rules/${ruleId}?organization_id=${organizationId}`, {
      method: "PATCH",
      body: JSON.stringify(updates),
    }),
  deleteAutomationRule: (organizationId: string, ruleId: string) =>
    request<{ deleted: boolean }>(`/api/v1/automation/rules/${ruleId}?organization_id=${organizationId}`, {
      method: "DELETE",
    }),
  listAutomationEvents: (organizationId: string) =>
    request<AutomationEvent[]>(`/api/v1/automation/events?organization_id=${organizationId}`),
  ingestAutomationEvent: (
    organizationId: string,
    event: { event_type: string; source_type?: string; source_id?: string; payload: Record<string, unknown> },
  ) =>
    request<{ data: AutomationEvent; created: boolean; workflow_runs: string[] }>(
      `/api/v1/automation/events?organization_id=${organizationId}`,
      { method: "POST", body: JSON.stringify(event) },
    ),
  getAutomationConfig: (organizationId: string) =>
    request<AutomationSettings>(`/api/v1/automation/config?organization_id=${organizationId}`),
  updateAutomationConfig: (organizationId: string, updates: Record<string, unknown>) =>
    request<AutomationSettings>(`/api/v1/automation/config?organization_id=${organizationId}`, {
      method: "PATCH",
      body: JSON.stringify(updates),
    }),
  listPurchaseOrders: (organizationId: string) =>
    request<PurchaseOrder[]>(`/api/v1/automation/purchase-orders?organization_id=${organizationId}`),
  getPurchaseOrder: (organizationId: string, poId: string) =>
    request<PurchaseOrder>(`/api/v1/automation/purchase-orders/${poId}?organization_id=${organizationId}`),
  createPurchaseOrder: (
    organizationId: string,
    order: { product_id: string; store_id: string; supplier_id?: string; quantity?: number; unit_cost_minor?: number },
  ) =>
    request<PurchaseOrder>(`/api/v1/automation/purchase-orders?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify(order),
    }),
  submitPurchaseOrder: (organizationId: string, poId: string) =>
    request<{ data: PurchaseOrder; decision: Decision }>(
      `/api/v1/automation/purchase-orders/${poId}/submit?organization_id=${organizationId}`,
      { method: "POST" },
    ),
  receivePurchaseOrder: (organizationId: string, poId: string) =>
    request<{ data: PurchaseOrder }>(`/api/v1/automation/purchase-orders/${poId}/receive?organization_id=${organizationId}`, {
      method: "POST",
    }),
  cancelPurchaseOrder: (organizationId: string, poId: string) =>
    request<{ data: PurchaseOrder }>(`/api/v1/automation/purchase-orders/${poId}/cancel?organization_id=${organizationId}`, {
      method: "POST",
    }),
  decideWorkflowApproval: (organizationId: string, approvalId: string, decision: "approve" | "reject", reason?: string) =>
    request<{ approval: Approval; workflow_run?: WorkflowRun; execution?: Record<string, unknown> }>(
      `/api/v1/automation/approvals/${approvalId}/${decision}?organization_id=${organizationId}`,
      { method: "POST", body: JSON.stringify({ reason: reason || null }) },
    ),
  rollbackDraft: (organizationId: string, draftId: string) =>
    request<{ rollback_draft_id: string; listing_id: string; title: string; status: string; note: string }>(
      `/api/v1/automation/listings/drafts/${draftId}/rollback?organization_id=${organizationId}`,
      { method: "POST" },
    ),
  getEmergencyStop: (organizationId: string) =>
    request<{ active: boolean; reason: string | null; activated_by_user_id: string | null; activated_at: string | null }>(
      `/api/v1/permissions/emergency-stop?organization_id=${organizationId}`,
    ),
  activateEmergencyStop: (organizationId: string, reason?: string) =>
    request<{ active: boolean; reason: string | null }>(`/api/v1/permissions/emergency-stop?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify({ reason: reason || null }),
    }),
  releaseEmergencyStop: (organizationId: string) =>
    request<{ active: boolean }>(`/api/v1/permissions/emergency-stop/release?organization_id=${organizationId}`, {
      method: "POST",
    }),
  listPlans: (organizationId: string) =>
    request<Plan[]>(`/api/v1/billing/plans?organization_id=${organizationId}`),
  getSubscription: (organizationId: string) =>
    request<SubscriptionInfo>(`/api/v1/billing/subscription?organization_id=${organizationId}`),
  subscribe: (organizationId: string, planName: string, paymentMethod = "pm_card_visa") =>
    request<SubscriptionInfo>(`/api/v1/billing/subscriptions?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify({ plan_name: planName, payment_method: paymentMethod }),
    }),
  changePlan: (organizationId: string, planName: string) =>
    request<SubscriptionInfo>(`/api/v1/billing/subscriptions/change-plan?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify({ plan_name: planName }),
    }),
  cancelSubscription: (organizationId: string, atPeriodEnd = true) =>
    request<SubscriptionInfo>(`/api/v1/billing/subscriptions/cancel?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify({ at_period_end: atPeriodEnd }),
    }),
  reactivateSubscription: (organizationId: string) =>
    request<SubscriptionInfo>(`/api/v1/billing/subscriptions/reactivate?organization_id=${organizationId}`, {
      method: "POST",
    }),
  getUsage: (organizationId: string) =>
    request<UsageMetrics>(`/api/v1/billing/usage?organization_id=${organizationId}`),
  listInvoices: (organizationId: string) =>
    request<Invoice[]>(`/api/v1/billing/invoices?organization_id=${organizationId}`),
  generateInvoice: (organizationId: string) =>
    request<Invoice>(`/api/v1/billing/invoices/generate?organization_id=${organizationId}`, {
      method: "POST",
    }),
  listPaymentAttempts: (organizationId: string) =>
    request<PaymentAttempt[]>(`/api/v1/billing/payment-attempts?organization_id=${organizationId}`),
  listNotifications: (organizationId: string, unreadOnly = false) =>
    requestFull<{ data: AppNotification[]; unread_count: number }>(
      `/api/v1/notifications?organization_id=${organizationId}${unreadOnly ? "&unread_only=true" : ""}`,
    ),
  markNotificationRead: (organizationId: string, notificationId: string) =>
    request<AppNotification>(`/api/v1/notifications/${notificationId}/read?organization_id=${organizationId}`, {
      method: "POST",
    }),
  markAllNotificationsRead: (organizationId: string) =>
    request<{ marked_read: number }>(`/api/v1/notifications/read-all?organization_id=${organizationId}`, {
      method: "POST",
    }),
  getNotificationPreferences: (organizationId: string) =>
    request<NotificationPreferences>(`/api/v1/notifications/preferences?organization_id=${organizationId}`),
  updateNotificationPreferences: (organizationId: string, updates: Partial<NotificationPreferences>) =>
    request<NotificationPreferences>(`/api/v1/notifications/preferences?organization_id=${organizationId}`, {
      method: "PATCH",
      body: JSON.stringify(updates),
    }),
  listReports: (organizationId: string) =>
    request<ReportItem[]>(`/api/v1/reports?organization_id=${organizationId}`),
  generateReport: (organizationId: string, reportType: string, days?: number) =>
    request<ReportItem>(`/api/v1/reports/generate?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify({ report_type: reportType, days }),
    }),
  getAnalyticsOverview: (organizationId: string, days = 30) =>
    request<AnalyticsOverview>(`/api/v1/analytics/overview?organization_id=${organizationId}&days=${days}`),
  exportReportCsv: async (organizationId: string, reportId: string) => {
    const token = getToken();
    const response = await fetch(
      `${API_URL}/api/v1/reports/${reportId}/export.csv?organization_id=${organizationId}`,
      { headers: token ? { Authorization: `Bearer ${token}` } : {} },
    );
    if (!response.ok) throw new Error(`Export failed with status ${response.status}`);
    return response.text();
  },
  health: async () => {
    const response = await fetch(`${API_URL}/health`);
    return response.json();
  },
  listPublicPlans: () =>
    request<{ plans: PublicPlan[]; price_status: string }>(`/api/v1/launch/plans`),
  getOnboarding: (organizationId: string) =>
    request<OnboardingProgress>(`/api/v1/launch/organizations/${organizationId}/onboarding`),
  advanceOnboarding: (organizationId: string, step: string, planName?: string) =>
    request<OnboardingProgress>(`/api/v1/launch/organizations/${organizationId}/onboarding/advance`, {
      method: "POST",
      body: JSON.stringify({ step, plan_name: planName ?? null }),
    }),
  getLaunchMetrics: (organizationId: string) =>
    request<LaunchMetrics>(`/api/v1/launch/organizations/${organizationId}/metrics`),
  listSupportRequests: (organizationId: string) =>
    request<SupportRequest[]>(`/api/v1/launch/organizations/${organizationId}/support-requests`),
  createSupportRequest: (organizationId: string, subject: string, category: string, body: string) =>
    request<SupportRequest>(`/api/v1/launch/organizations/${organizationId}/support-requests`, {
      method: "POST",
      body: JSON.stringify({ subject, category, body }),
    }),
  replySupportRequest: (organizationId: string, requestId: string, body: string) =>
    request<SupportRequest>(
      `/api/v1/launch/organizations/${organizationId}/support-requests/${requestId}/replies`,
      { method: "POST", body: JSON.stringify({ body }) },
    ),
  listAlertRules: (organizationId: string) =>
    request<AlertRule[]>(`/api/v1/launch/organizations/${organizationId}/alert-rules`),
  createAlertRule: (organizationId: string, name: string, metric: string, threshold: number, severity: string) =>
    request<{ id: string; name: string; metric: string; threshold: number }>(
      `/api/v1/launch/organizations/${organizationId}/alert-rules`,
      { method: "POST", body: JSON.stringify({ name, metric, threshold, severity }) },
    ),
  runBetaReadiness: (organizationId: string) =>
    request<{ id: string; summary: BetaReadinessSummary }>(
      `/api/v1/launch/organizations/${organizationId}/beta-readiness/run`,
      { method: "POST", body: JSON.stringify({}) },
    ),
  getBetaReadinessLatest: (organizationId: string) =>
    request<{ id: string; summary: BetaReadinessSummary; created_at: string } | null>(
      `/api/v1/launch/organizations/${organizationId}/beta-readiness/latest`,
    ),
  getDemandForecast: (organizationId: string, productId: string, method = "moving_average", horizonDays = 7) =>
    request<Forecast>(
      `/api/v1/advanced/forecasts/demand?organization_id=${organizationId}&product_id=${productId}&method=${method}&horizon_days=${horizonDays}`,
    ),
  getInventoryForecast: (organizationId: string, productId: string) =>
    request<Forecast>(
      `/api/v1/advanced/forecasts/inventory?organization_id=${organizationId}&product_id=${productId}`,
    ),
  listForecasts: (organizationId: string, productId?: string) =>
    request<Forecast[]>(
      `/api/v1/advanced/forecasts?organization_id=${organizationId}${productId ? `&product_id=${productId}` : ""}`,
    ),
  getTrend: (organizationId: string, productId: string, days = 30) =>
    request<Record<string, unknown>>(
      `/api/v1/advanced/trends?organization_id=${organizationId}&product_id=${productId}&days=${days}`,
    ),
  scanAdvancedAlerts: (organizationId: string, days = 30) =>
    request<{ raised: { kind: string; alert_id: string; product_id: string }[]; count: number }>(
      `/api/v1/advanced/alerts/scan?organization_id=${organizationId}&days=${days}`,
      { method: "POST", body: JSON.stringify({}) },
    ),
  listAdvancedAlerts: (organizationId: string, status?: string) =>
    request<AdvancedAlert[]>(
      `/api/v1/advanced/alerts?organization_id=${organizationId}${status ? `&status=${status}` : ""}`,
    ),
  resolveAdvancedAlert: (organizationId: string, alertId: string) =>
    request<AdvancedAlert>(`/api/v1/advanced/alerts/${alertId}/resolve?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  getSupplierRisk: (organizationId: string, supplierId: string) =>
    request<Record<string, unknown>>(
      `/api/v1/advanced/supplier-risk?organization_id=${organizationId}&supplier_id=${supplierId}`,
    ),
  getSentiment: (organizationId: string, productId?: string, days = 90) =>
    request<Record<string, unknown>>(
      `/api/v1/advanced/sentiment?organization_id=${organizationId}&days=${days}${productId ? `&product_id=${productId}` : ""}`,
    ),
  getReturnPatterns: (organizationId: string, days = 90) =>
    request<Record<string, unknown>>(`/api/v1/advanced/returns?organization_id=${organizationId}&days=${days}`),
  getCrossMarketplace: (organizationId: string, days = 30) =>
    request<Record<string, unknown>>(
      `/api/v1/advanced/cross-marketplace?organization_id=${organizationId}&days=${days}`,
    ),
  getAgentPerformance: (organizationId: string, days = 30) =>
    request<Record<string, unknown>>(`/api/v1/advanced/performance?organization_id=${organizationId}&days=${days}`),
  getWorkflowOptimization: (organizationId: string, days = 30) =>
    request<Record<string, unknown>>(
      `/api/v1/advanced/workflow-optimization?organization_id=${organizationId}&days=${days}`,
    ),
  listOptimizationSuggestions: (organizationId: string, status?: string) =>
    request<{ id: string; area: string; suggestion: string; evidence: Record<string, unknown>; status: string }[]>(
      `/api/v1/advanced/optimization-suggestions?organization_id=${organizationId}${status ? `&status=${status}` : ""}`,
    ),
  dismissOptimizationSuggestion: (organizationId: string, suggestionId: string) =>
    request<{ id: string; status: string }>(
      `/api/v1/advanced/optimization-suggestions/${suggestionId}/dismiss?organization_id=${organizationId}`,
      { method: "POST", body: JSON.stringify({}) },
    ),
  getAdvancedReport: (organizationId: string, days = 30) =>
    request<Record<string, unknown>>(`/api/v1/advanced/report?organization_id=${organizationId}&days=${days}`),
  listAgentPlans: (organizationId: string) =>
    request<AgentPlan[]>(`/api/v1/advanced/plans?organization_id=${organizationId}`),
  createAgentPlan: (organizationId: string, name: string, steps: unknown[], description?: string) =>
    request<AgentPlan>(`/api/v1/advanced/plans?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify({ name, steps, description: description ?? null }),
    }),
  executeAgentPlan: (organizationId: string, planId: string) =>
    request<Record<string, unknown>>(`/api/v1/advanced/plans/${planId}/execute?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  getDropshippingOverview: (organizationId: string) =>
    request<Record<string, unknown>[]>(`/api/v1/dropshipping/overview?organization_id=${organizationId}`),
  getDropshippingMatches: (organizationId: string, productId: string) =>
    request<Record<string, unknown>>(
      `/api/v1/dropshipping/products/${productId}/matches?organization_id=${organizationId}`,
    ),
  getDropshippingMonitoring: (organizationId: string, productId: string) =>
    request<Record<string, unknown>>(
      `/api/v1/dropshipping/products/${productId}/monitoring?organization_id=${organizationId}`,
    ),
  getDropshippingFulfillment: (organizationId: string, days = 30) =>
    request<Record<string, unknown>>(`/api/v1/dropshipping/fulfillment?organization_id=${organizationId}&days=${days}`),
  getDropshippingAlternatives: (organizationId: string, productId: string) =>
    request<Record<string, unknown>>(
      `/api/v1/dropshipping/products/${productId}/alternatives?organization_id=${organizationId}`,
    ),
  getDropshippingProfitImpact: (organizationId: string, productId: string) =>
    request<Record<string, unknown>>(
      `/api/v1/dropshipping/products/${productId}/profit-impact?organization_id=${organizationId}`,
    ),
  runSupplierFailureCheck: (organizationId: string) =>
    request<{ raised: { alert_id: string; supplier_id: string; reused: boolean }[]; count: number }>(
      `/api/v1/dropshipping/supplier-failure-check?organization_id=${organizationId}`,
      { method: "POST", body: JSON.stringify({}) },
    ),
  listSupplierSwitchRequests: (organizationId: string, status?: string) =>
    request<SupplierSwitchRequest[]>(
      `/api/v1/dropshipping/switch-requests?organization_id=${organizationId}${status ? `&status=${status}` : ""}`,
    ),
  createSupplierSwitchRequest: (
    organizationId: string,
    productId: string,
    toSupplierId: string,
    toSupplierProductId: string,
    reason: string,
  ) =>
    request<SupplierSwitchRequest>(`/api/v1/dropshipping/switch-requests?organization_id=${organizationId}`, {
      method: "POST",
      body: JSON.stringify({
        product_id: productId,
        to_supplier_id: toSupplierId,
        to_supplier_product_id: toSupplierProductId,
        reason,
      }),
    }),
  approveSupplierSwitch: (organizationId: string, requestId: string, reason?: string) =>
    request<Record<string, unknown>>(
      `/api/v1/dropshipping/switch-requests/${requestId}/approve?organization_id=${organizationId}`,
      { method: "POST", body: JSON.stringify({ reason: reason ?? null }) },
    ),
  rejectSupplierSwitch: (organizationId: string, requestId: string, reason?: string) =>
    request<Record<string, unknown>>(
      `/api/v1/dropshipping/switch-requests/${requestId}/reject?organization_id=${organizationId}`,
      { method: "POST", body: JSON.stringify({ reason: reason ?? null }) },
    ),

  // Enterprise (v1.5)
  listTeams: (organizationId: string) =>
    request<Team[]>(`/api/v1/organizations/${organizationId}/teams`),
  createTeam: (organizationId: string, name: string, description = "") =>
    request<Team>(`/api/v1/organizations/${organizationId}/teams`, {
      method: "POST",
      body: JSON.stringify({ name, description }),
    }),
  listCustomRoles: (organizationId: string) =>
    request<{ data: CustomRole[]; available_keys: string[] }>(
      `/api/v1/organizations/${organizationId}/custom-roles`,
    ),
  createCustomRole: (organizationId: string, name: string, permissionKeys: string[]) =>
    request<CustomRole>(`/api/v1/organizations/${organizationId}/custom-roles`, {
      method: "POST",
      body: JSON.stringify({ name, permission_keys: permissionKeys }),
    }),
  getEffectivePermissions: (organizationId: string) =>
    request<{ role: string; custom_role_id: string | null; permissions: string[] }>(
      `/api/v1/organizations/${organizationId}/effective-permissions`,
    ),
  getOrganizationSettings: (organizationId: string) =>
    request<OrganizationSettings>(`/api/v1/organizations/${organizationId}/settings`),
  updateOrganizationSettings: (organizationId: string, patch: Record<string, unknown>) =>
    request<OrganizationSettings>(`/api/v1/organizations/${organizationId}/settings`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  getAuditReport: (
    organizationId: string,
    days = 30,
    filters: { action?: string; result?: string } = {},
  ) => {
    const query = new URLSearchParams({ days: String(days) });
    if (filters.action) query.set("action", filters.action);
    if (filters.result) query.set("result", filters.result);
    return request<{ days: number; total_returned: number; by_action: Record<string, number>; entries: Record<string, unknown>[] }>(
      `/api/v1/organizations/${organizationId}/audit-report?${query.toString()}`,
    );
  },
  exportAuditCsv: async (organizationId: string, days = 30) => {
    const token = getToken();
    const response = await fetch(
      `${API_URL}/api/v1/organizations/${organizationId}/audit-report/export.csv?days=${days}`,
      { headers: token ? { Authorization: `Bearer ${token}` } : {} },
    );
    if (!response.ok) throw new Error(`Export failed with status ${response.status}`);
    return response.text();
  },
  listIntegrationSettings: (organizationId: string) =>
    request<{ provider: string; enabled: boolean; rate_limit_per_minute: number | null; webhooks_enabled: boolean; auto_sync_enabled: boolean }[]>(
      `/api/v1/organizations/${organizationId}/integration-settings`,
    ),
  updateIntegrationSetting: (organizationId: string, provider: string, patch: Record<string, unknown>) =>
    request<Record<string, unknown>>(`/api/v1/organizations/${organizationId}/integration-settings/${provider}`, {
      method: "PUT",
      body: JSON.stringify(patch),
    }),
  getAiBudget: (organizationId: string) =>
    request<AiBudget>(`/api/v1/organizations/${organizationId}/ai-cost-budget`),
  updateAiBudget: (organizationId: string, patch: Record<string, unknown>) =>
    request<AiBudget>(`/api/v1/organizations/${organizationId}/ai-cost-budget`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  getReadiness: (organizationId: string) =>
    request<Readiness>(`/api/v1/organizations/${organizationId}/readiness`),
  storeReadinessReview: (organizationId: string) =>
    request<Record<string, unknown>>(`/api/v1/organizations/${organizationId}/readiness/review`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  getSlaBreaches: (organizationId: string) =>
    request<SlaBreach[]>(`/api/v1/organizations/${organizationId}/sla-breaches`),
  listSlaPolicies: (organizationId: string) =>
    request<SlaPolicy[]>(`/api/v1/organizations/${organizationId}/sla-policies`),
  upsertSlaPolicy: (organizationId: string, category: string, firstResponseMinutes: number, resolutionMinutes: number) =>
    request<SlaPolicy>(`/api/v1/organizations/${organizationId}/sla-policies`, {
      method: "POST",
      body: JSON.stringify({
        category,
        first_response_minutes: firstResponseMinutes,
        resolution_minutes: resolutionMinutes,
      }),
    }),
  assignSupportRequest: (organizationId: string, requestId: string, userId: string) =>
    request<{ request_id: string; assigned_to_user_id: string; status: string }>(
      `/api/v1/organizations/${organizationId}/support-requests/${requestId}/assign`,
      {
        method: "POST",
        body: JSON.stringify({ user_id: userId }),
      },
    ),
};
