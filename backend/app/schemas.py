from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models import AuditAction, CustomerStatus, PaymentStatus


# --- Auth Schemas ---


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    admin_email: str


class AdminUser(BaseModel):
    email: str
    auth_provider: str = "local_jwt"


# --- Vendor / Dashboard Schemas ---


class VendorSnapshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    vendor_id: str | None = None
    vendor_email: str | None = None
    vendor_status: str
    plan_name: str
    users_allowed: int
    current_users: int
    can_register_new: bool
    can_generate_vouchers: bool
    paid_until: datetime | None = None
    last_synced_at: datetime | None = None


class DashboardOverviewOut(BaseModel):
    vendor: VendorSnapshotOut | None = None
    total_customers: int
    active_customers: int
    expiring_soon_count: int
    expired_count: int
    removed_count: int
    unpaid_count: int
    expiring_soon_days: int
    rate_limiter: dict[str, Any]
    mock_mode: bool = False


class SyncResultOut(BaseModel):
    vendor: VendorSnapshotOut
    synced_accounts: int
    created_customers: int
    updated_customers: int
    marked_removed: int
    tokens_backfilled: int
    synced_at: datetime


# --- Customer Schemas ---


class CustomerOut(BaseModel):
    """Public customer view for the dashboard. NEVER includes raw api_token."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: str
    torbox_auth_id: str | None = None
    has_api_token: bool = False
    stremio_email: str | None = None
    stremio_notes: str | None = None
    plan_name: str
    status: str
    premium_expires_at: datetime | None = None
    payment_status: str
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class CustomerListOut(BaseModel):
    items: list[CustomerOut]
    total: int


class CustomerProvisionRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    stremio_email: EmailStr | None = None
    stremio_notes: str | None = Field(default=None, max_length=2000)
    payment_status: PaymentStatus = PaymentStatus.PAID
    notes: str | None = Field(default=None, max_length=2000)
    template_id: uuid.UUID | None = None

    @field_validator("stremio_email", mode="before")
    @classmethod
    def empty_string_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class CustomerProvisionResponse(BaseModel):
    customer: CustomerOut
    generated_password: str | None = None
    account_existed: bool = False
    addon_setup_url: str | None = None
    stremio_deep_link: str | None = None
    template_name: str | None = None
    warnings: list[str] = Field(default_factory=list)


class CustomerUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    stremio_email: EmailStr | None = None
    stremio_notes: str | None = Field(default=None, max_length=2000)
    payment_status: PaymentStatus | None = None
    status: CustomerStatus | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("stremio_email", mode="before")
    @classmethod
    def empty_string_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class CustomerRemoveRequest(BaseModel):
    unlink_in_torbox: bool = True
    reason: str | None = Field(default=None, max_length=500)


class CustomerRemoveResponse(BaseModel):
    customer: CustomerOut
    unlinked_in_torbox: bool
    detail: str


class AddonUrlRequest(BaseModel):
    template_id: uuid.UUID | None = None


class AddonUrlResponse(BaseModel):
    customer_id: uuid.UUID
    template_id: uuid.UUID | None = None
    template_name: str
    manifest_url: str
    stremio_deep_link: str


class RevealTokenResponse(BaseModel):
    customer_id: uuid.UUID
    torbox_auth_id: str | None = None
    api_token: str
    warning: str = "One-time reveal logged to audit trail. Store securely and close when finished."


# --- Addon Template Schemas ---


class AddonTemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    url_template: str = Field(min_length=10, max_length=2000)
    is_default: bool = False

    @field_validator("url_template")
    @classmethod
    def validate_placeholder(cls, value: str) -> str:
        trimmed = value.strip()
        if "{api_token}" not in trimmed:
            raise ValueError("URL template must include the {api_token} placeholder.")
        if not (
            trimmed.startswith("https://")
            or trimmed.startswith("http://")
            or trimmed.startswith("stremio://")
        ):
            raise ValueError("URL template must start with https://, http://, or stremio://.")
        return trimmed


class AddonTemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    url_template: str | None = Field(default=None, min_length=10, max_length=2000)
    is_default: bool | None = None

    @field_validator("url_template")
    @classmethod
    def validate_placeholder(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if "{api_token}" not in trimmed:
            raise ValueError("URL template must include the {api_token} placeholder.")
        if not (
            trimmed.startswith("https://")
            or trimmed.startswith("http://")
            or trimmed.startswith("stremio://")
        ):
            raise ValueError("URL template must start with https://, http://, or stremio://.")
        return trimmed


class AddonTemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None = None
    url_template: str
    is_default: bool
    created_at: datetime
    updated_at: datetime


# --- Audit Log Schemas ---


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    action: str
    actor: str
    target_customer_id: uuid.UUID | None = None
    target_email: str | None = None
    details: dict[str, Any] | None = None
    created_at: datetime


class AuditLogPageOut(BaseModel):
    items: list[AuditLogOut]
    total: int
    page: int
    page_size: int
    total_pages: int
    available_actions: list[str] = Field(
        default_factory=lambda: [action.value for action in AuditAction]
    )
