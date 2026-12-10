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
