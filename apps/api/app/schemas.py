"""Pydantic request and response schemas.

Money is integer minor units with a currency code, settled in v0.2.
Dates are UTC ISO 8601. IDs are UUID strings.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict = {}


class ErrorResponse(BaseModel):
    error: ErrorBody


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    email_verified: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=200)
    full_name: str = Field(min_length=1, max_length=200)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut


class RefreshIn(BaseModel):
    refresh_token: str


class LogoutIn(BaseModel):
    refresh_token: str


class VerifyEmailIn(BaseModel):
    token: str


class RequestPasswordResetIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str
    new_password: str = Field(min_length=12, max_length=200)


class ProfileUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)


class OrganizationIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    timezone: str = Field(default="UTC", max_length=64)
    currency_code: str = Field(default="USD", min_length=3, max_length=3)


class OrganizationUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    timezone: str | None = Field(default=None, max_length=64)
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)


class OrganizationOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    timezone: str
    currency_code: str
    role: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    full_name: str
    role: str
    joined_at: datetime


class MemberInviteIn(BaseModel):
    email: EmailStr
    role: str = Field(default="viewer")


class MemberRoleIn(BaseModel):
    role: str


class StoreIn(BaseModel):
    provider: str
    provider_store_id: str = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    url: str | None = Field(default=None, max_length=500)
    currency_code: str = Field(default="USD", min_length=3, max_length=3)


class StoreOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    provider: str
    provider_store_id: str
    name: str
    url: str | None
    currency_code: str
    status: str
    last_synced_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class HealthOut(BaseModel):
    status: str
    database: str
    redis: str


class StoreConnectIn(BaseModel):
    store_id: uuid.UUID


class StoreConnectOut(BaseModel):
    provider: str
    authorization_url: str
    state: str
    configured: bool


class SyncRunOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    store_id: uuid.UUID
    sync_type: str
    status: str
    started_at: datetime | None
    finished_at: datetime | None
    records_processed: int
    records_created: int
    records_updated: int
    records_failed: int
    error_code: str | None
    error_message: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class SyncStartIn(BaseModel):
    sync_type: str = Field(default="full", max_length=30)
    idempotency_key: str | None = Field(default=None, max_length=200)


class CapabilityOut(BaseModel):
    provider: str
    provider_version: str
    operation: str
    support_status: str
    notes: str
    verified_at: datetime | None
    verified_by: str | None

    model_config = {"from_attributes": True}


class ProductOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    sku: str | None
    name: str
    description: str | None
    brand: str | None
    gtin: str | None
    category: str | None
    image_url: str | None
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ListingOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    store_id: uuid.UUID
    product_id: uuid.UUID | None
    provider_listing_id: str
    title: str
    price_minor: int | None
    currency_code: str
    quantity: int | None
    status: str
    last_synced_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class OrderOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    store_id: uuid.UUID
    provider_order_id: str
    order_number: str | None
    status: str
    total_minor: int | None
    currency_code: str
    ordered_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class SupplierIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    website: str | None = Field(default=None, max_length=500)
    contact_email: str | None = Field(default=None, max_length=320)
    status: str = Field(default="unverified", max_length=20)


class SupplierUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    website: str | None = Field(default=None, max_length=500)
    contact_email: str | None = Field(default=None, max_length=320)
    status: str | None = Field(default=None, max_length=20)


class SupplierOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    website: str | None
    contact_email: str | None
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class SupplierProductOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    supplier_id: uuid.UUID
    supplier_product_id: str
    name: str
    sku: str | None
    gtin: str | None
    price_minor: int | None
    currency_code: str
    stock_quantity: int | None
    shipping_estimate_days: int | None
    last_checked_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class CsvImportOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    import_type: str
    file_name: str
    rows_total: int
    rows_succeeded: int
    rows_failed: int
    status: str
    error_summary_json: dict
    created_at: datetime

    model_config = {"from_attributes": True}


class SupplierMappingIn(BaseModel):
    product_id: uuid.UUID
    supplier_product_id: str = Field(min_length=1, max_length=300)
    match_type: str = Field(default="manual", max_length=20)


class ProductIn(BaseModel):
    sku: str | None = Field(default=None, max_length=200)
    name: str = Field(min_length=1, max_length=500)
    description: str | None = None
    brand: str | None = Field(default=None, max_length=200)
    gtin: str | None = Field(default=None, max_length=50)
    upc: str | None = Field(default=None, max_length=50)
    ean: str | None = Field(default=None, max_length=50)
    category: str | None = Field(default=None, max_length=200)
    image_url: str | None = Field(default=None, max_length=1000)
    status: str = Field(default="active", max_length=30)


class ProductUpdateIn(BaseModel):
    sku: str | None = Field(default=None, max_length=200)
    name: str | None = Field(default=None, min_length=1, max_length=500)
    description: str | None = None
    brand: str | None = Field(default=None, max_length=200)
    gtin: str | None = Field(default=None, max_length=50)
    upc: str | None = Field(default=None, max_length=50)
    ean: str | None = Field(default=None, max_length=50)
    category: str | None = Field(default=None, max_length=200)
    image_url: str | None = Field(default=None, max_length=1000)
    status: str | None = Field(default=None, max_length=30)


class ProductVariantIn(BaseModel):
    sku: str | None = Field(default=None, max_length=200)
    name: str = Field(min_length=1, max_length=500)
    gtin: str | None = Field(default=None, max_length=50)
    upc: str | None = Field(default=None, max_length=50)
    ean: str | None = Field(default=None, max_length=50)
    attributes: dict = {}
    price_minor: int | None = Field(default=None, ge=0)
    currency_code: str = Field(default="USD", min_length=3, max_length=3)
    image_url: str | None = Field(default=None, max_length=1000)
    status: str = Field(default="active", max_length=30)


class ProductImageIn(BaseModel):
    url: str = Field(min_length=1, max_length=1000)
    variant_id: uuid.UUID | None = None
    position: int = Field(default=0, ge=0)
    is_primary: bool = False


class ProductMergeIn(BaseModel):
    duplicate_product_id: uuid.UUID


class ResearchRunIn(BaseModel):
    category: str | None = Field(default=None, max_length=200)
    provider: str | None = Field(default=None, max_length=30)
    store_id: uuid.UUID | None = None
    product_ids: list[uuid.UUID] = []


class ProfitCalculateIn(BaseModel):
    product_id: uuid.UUID
    store_id: uuid.UUID | None = None
    supplier_id: uuid.UUID | None = None
    selling_price_minor: int = Field(ge=0)
    currency_code: str = Field(default="USD", min_length=3, max_length=3)
    product_cost_minor: int = Field(default=0, ge=0)
    marketplace_fee_minor: int | None = Field(default=None, ge=0)
    payment_fee_minor: int | None = Field(default=None, ge=0)
    provider: str | None = Field(default=None, max_length=30)
    shipping_minor: int = Field(default=0, ge=0)
    fulfilment_minor: int = Field(default=0, ge=0)
    packaging_minor: int = Field(default=0, ge=0)
    tax_minor: int | None = Field(default=None, ge=0)
    advertising_minor: int = Field(default=0, ge=0)
    return_allowance_minor: int = Field(default=0, ge=0)


class ProfitSimulateIn(BaseModel):
    product_id: uuid.UUID
    base: ProfitCalculateIn
    scenarios: list[dict] = Field(default_factory=list)


class FeeRuleIn(BaseModel):
    provider: str = Field(min_length=1, max_length=30)
    fee_type: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=200)
    percent_bps: int = Field(default=0, ge=0, le=10000)
    flat_minor: int = Field(default=0, ge=0)
    currency_code: str = Field(default="USD", min_length=3, max_length=3)
    category: str | None = Field(default=None, max_length=200)
    active: bool = True


class TaxConfigIn(BaseModel):
    rate_bps: int = Field(ge=0, le=10000)
    applies_to: str = Field(default="selling_price", max_length=30)


class CurrencyRateIn(BaseModel):
    from_currency: str = Field(min_length=3, max_length=3)
    to_currency: str = Field(min_length=3, max_length=3)
    rate: str = Field(min_length=1, max_length=50)
    source: str = Field(default="manual", max_length=50)


class InventoryAdjustIn(BaseModel):
    store_id: uuid.UUID
    variant_id: uuid.UUID | None = None
    quantity_on_hand: int = Field(ge=0)
    reason: str = Field(default="adjustment", max_length=30)


class AlertResolveIn(BaseModel):
    status: str = Field(default="resolved", max_length=20)


class AgentConfigUpdateIn(BaseModel):
    enabled: bool | None = None
    permission_level: str | None = Field(default=None, max_length=20)
    schedule: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=100)
    token_budget: int | None = Field(default=None, ge=0)
    timeout_seconds: int | None = Field(default=None, ge=1, le=3600)
    retry_limit: int | None = Field(default=None, ge=0, le=5)
    settings: dict = Field(default_factory=dict)


class AgentRunStartIn(BaseModel):
    inputs: dict = Field(default_factory=dict)
    trigger: str = Field(default="manual", max_length=30)
    correlation_id: str | None = Field(default=None, max_length=100)


class ApprovalDecisionIn(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


class PermissionUpdateIn(BaseModel):
    agent_id: str = Field(min_length=1, max_length=100)
    action_type: str = Field(min_length=1, max_length=30)
    store_id: uuid.UUID | None = None
    permission_level: str = Field(min_length=1, max_length=20)
    requires_approval: bool = True
    spending_limit_minor: int | None = Field(default=None, ge=0)


class EmergencyStopIn(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


class ListingDraftCreateIn(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    description: str | None = None
    keywords: list[str] = Field(default_factory=list)
    attributes: dict = Field(default_factory=dict)


class OrderExceptionResolveIn(BaseModel):
    resolution: str = Field(min_length=1, max_length=2000)
    status: str = Field(default="resolved", max_length=20)


class SupportTemplateCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=30)
    body_template: str = Field(min_length=1)


class SupportDraftIn(BaseModel):
    template_id: uuid.UUID | None = None


class SupportSendIn(BaseModel):
    body: str = Field(min_length=1)


class CompetitorTrackingCreateIn(BaseModel):
    product_id: uuid.UUID | None = None
    competitor_store_id: uuid.UUID | None = None
    provider: str = Field(min_length=1, max_length=30)
    provider_listing_id: str = Field(min_length=1, max_length=300)
    enabled: bool = True


class AutomationRuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    trigger_type: str = Field(min_length=1, max_length=40)
    enabled: bool = True
    priority: int = Field(default=50, ge=0, le=100)
    condition_json: dict = Field(default_factory=dict)
    action_json: dict = Field(default_factory=dict)


class AutomationRuleUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    trigger_type: str | None = Field(default=None, min_length=1, max_length=40)
    enabled: bool | None = None
    priority: int | None = Field(default=None, ge=0, le=100)
    condition_json: dict | None = None
    action_json: dict | None = None


class AutomationEventIn(BaseModel):
    event_type: str = Field(min_length=1, max_length=40)
    source_type: str = Field(default="manual", min_length=1, max_length=40)
    source_id: str | None = Field(default=None, max_length=200)
    payload: dict = Field(default_factory=dict)


class WorkflowRunIn(BaseModel):
    workflow_name: str = Field(min_length=1, max_length=60)
    trigger: str = Field(default="manual", min_length=1, max_length=40)
    inputs: dict = Field(default_factory=dict)


class AgentPlanIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    steps: list = Field(min_length=1)


class SupplierSwitchRequestIn(BaseModel):
    product_id: uuid.UUID
    to_supplier_id: uuid.UUID
    to_supplier_product_id: str = Field(min_length=1, max_length=300)
    reason: str = Field(min_length=1, max_length=2000)


class PurchaseOrderCreateIn(BaseModel):
    product_id: uuid.UUID
    store_id: uuid.UUID
    supplier_id: uuid.UUID | None = None
    quantity: int | None = Field(default=None, ge=1)
    unit_cost_minor: int | None = Field(default=None, ge=0)


class AutomationSettingsIn(BaseModel):
    enabled: bool | None = None
    auto_execute_limit_minor: int | None = Field(default=None, ge=0)
    notify_on_decision: bool | None = None


# ---------------------------------------------------------------------------
# Phase 6 (v1.2, v1.2.1, v1.2.2): billing, notifications, reports, analytics
# ---------------------------------------------------------------------------


class SubscriptionCreateIn(BaseModel):
    plan_name: str = Field(min_length=1, max_length=50)
    payment_method: str | None = Field(default=None, max_length=100)


class SubscriptionChangeIn(BaseModel):
    plan_name: str = Field(min_length=1, max_length=50)


class SubscriptionCancelIn(BaseModel):
    at_period_end: bool = True


class InvoicePayIn(BaseModel):
    payment_method: str | None = Field(default=None, max_length=100)


class NotificationPreferencesIn(BaseModel):
    email_enabled: bool | None = None
    in_app_enabled: bool | None = None
    daily_summary: bool | None = None
    weekly_report: bool | None = None
    critical_alerts: bool | None = None
    categories_json: dict | None = None


class ReportGenerateIn(BaseModel):
    report_type: str = Field(min_length=1, max_length=30)
    days: int | None = Field(default=None, ge=1, le=365)


class OnboardingAdvanceIn(BaseModel):
    step: str = Field(min_length=1, max_length=30)
    plan_name: str | None = Field(default=None, max_length=50)


class SupportRequestCreateIn(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    category: str = Field(default="other", max_length=30)
    body: str = Field(default="", max_length=5000)


class SupportRequestReplyIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class SupportRequestStatusIn(BaseModel):
    status: str = Field(min_length=1, max_length=20)


class AlertRuleCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    metric: str = Field(min_length=1, max_length=30)
    threshold: int = Field(ge=0)
    severity: str = Field(default="warning", max_length=20)
    channel: str = Field(default="in_app", max_length=20)
    enabled: bool = True


# --- Phase 9: enterprise (v1.5) ---


class TeamCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=2000)


class TeamMemberIn(BaseModel):
    user_id: str = Field(min_length=1, max_length=50)


class CustomRoleCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=2000)
    permission_keys: list[str] = Field(default_factory=list)


class CustomRoleAssignIn(BaseModel):
    custom_role_id: str | None = None


class OrganizationSettingsIn(BaseModel):
    default_currency_code: str | None = Field(default=None, max_length=3)
    default_timezone: str | None = Field(default=None, max_length=64)
    default_language: str | None = Field(default=None, max_length=10)
    support_email: str | None = Field(default=None, max_length=320)
    notification_email: str | None = Field(default=None, max_length=320)
    weekly_report_day: str | None = Field(default=None, max_length=10)


class AiCostBudgetIn(BaseModel):
    monthly_token_budget: int | None = Field(default=None, ge=0)
    per_run_token_cap: int | None = Field(default=None, ge=0)
    monthly_spend_cap_minor: int | None = Field(default=None, ge=0)
    price_per_million_tokens_minor: int | None = Field(default=None, ge=0)
    preferred_model: str | None = Field(default=None, max_length=100)
    fallback_model: str | None = Field(default=None, max_length=100)
    enforce_budget: bool | None = None


class RetentionPolicyIn(BaseModel):
    category: str = Field(min_length=1, max_length=30)
    retain_days: int = Field(ge=1, le=3650)
    enabled: bool = True


class UsageOverrideIn(BaseModel):
    metric: str = Field(min_length=1, max_length=40)
    limit_value: int = Field(ge=-1)
    reason: str = Field(default="", max_length=1000)
    expires_at: str | None = None


class IntegrationSettingIn(BaseModel):
    enabled: bool | None = None
    rate_limit_per_minute: int | None = Field(default=None, ge=1)
    webhooks_enabled: bool | None = None
    auto_sync_enabled: bool | None = None


class BillingProfileIn(BaseModel):
    billing_email: str | None = Field(default=None, max_length=320)
    billing_name: str | None = Field(default=None, max_length=200)
    tax_id: str | None = Field(default=None, max_length=100)
    purchase_order_required: bool | None = None
    invoice_approval_required: bool | None = None
    dunning_retry_days: int | None = Field(default=None, ge=0, le=30)


class SlaPolicyIn(BaseModel):
    category: str = Field(min_length=1, max_length=30)
    first_response_minutes: int = Field(ge=1, le=43200)
    resolution_minutes: int = Field(ge=1, le=43200)


class SupportAssignIn(BaseModel):
    user_id: str = Field(min_length=1, max_length=50)


class OrganizationDeleteIn(BaseModel):
    confirm: str = Field(min_length=1, max_length=20)
    export_verified: bool = False
