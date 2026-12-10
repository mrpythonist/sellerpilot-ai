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
