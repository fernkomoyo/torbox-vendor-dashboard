from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_serializer, field_validator, model_validator

from app.models import AuditAction, CustomerStatus, PaymentStatus, TemplateType


def _ensure_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


class UTCBaseModel(BaseModel):
    """Ensures naive datetimes from SQLite local dev are serialized with UTC timezone info."""

    @field_serializer("*", when_used="json", check_fields=False)
    def serialize_datetimes(self, value: Any) -> Any:
        if isinstance(value, datetime):
            return _ensure_utc(value)
        return value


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


class VendorSnapshotOut(UTCBaseModel):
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


class CustomerOut(UTCBaseModel):
    """Public customer view for the dashboard. NEVER includes raw api_token."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: str
    torbox_auth_id: str | None = None
    has_api_token: bool = False
    stremio_email: str | None = None
    stremio_notes: str | None = None
    aiostreams_uuid: str | None = None
    aiostreams_instance_url: str | None = None
    aiostreams_manifest_url: str | None = None
    has_aiostreams_profile: bool = False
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
    delete_aiostreams: bool = True
    reason: str | None = Field(default=None, max_length=500)


class CustomerRemoveResponse(BaseModel):
    customer: CustomerOut
    unlinked_in_torbox: bool
    aiostreams_deleted: bool = False
    detail: str


class AddonUrlRequest(BaseModel):
    template_id: uuid.UUID | None = None
    force_update: bool = False


class AddonUrlResponse(BaseModel):
    customer_id: uuid.UUID
    template_id: uuid.UUID | None = None
    template_name: str
    template_type: str = TemplateType.URL_TEMPLATE.value
    manifest_url: str
    stremio_deep_link: str
    aiostreams_uuid: str | None = None
    aiostreams_action: str | None = None  # "cached" | "created" | "updated"


class RevealTokenResponse(BaseModel):
    customer_id: uuid.UUID
    torbox_auth_id: str | None = None
    api_token: str
    warning: str = "One-time reveal logged to audit trail. Store securely and close when finished."


# --- Addon Template Schemas ---


class AddonTemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    template_type: TemplateType = TemplateType.URL_TEMPLATE
    url_template: str = Field(min_length=8, max_length=4000)
    config_json: dict[str, Any] | None = None
    is_default: bool = False

    @model_validator(mode="after")
    def validate_by_type(self) -> AddonTemplateCreate:
        trimmed = self.url_template.strip()
        if not (
            trimmed.startswith("https://")
            or trimmed.startswith("http://")
            or trimmed.startswith("stremio://")
        ):
            raise ValueError("URL must start with https://, http://, or stremio://.")

        if self.template_type == TemplateType.URL_TEMPLATE:
            if "{api_token}" not in trimmed:
                raise ValueError("URL template must include the {api_token} placeholder.")
        elif self.template_type == TemplateType.AIOSTREAMS_CONFIG:
            if not isinstance(self.config_json, dict) or len(self.config_json) == 0:
                raise ValueError("AIOStreams template requires an exported AIOStreams JSON config object.")

        self.url_template = trimmed
        return self


class AddonTemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    template_type: TemplateType | None = None
    url_template: str | None = Field(default=None, min_length=8, max_length=4000)
    config_json: dict[str, Any] | None = None
    is_default: bool | None = None


class AddonTemplateOut(UTCBaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None = None
    template_type: str = TemplateType.URL_TEMPLATE.value
    url_template: str
    config_json: dict[str, Any] | None = None
    config_summary: dict[str, Any] | None = None
    is_default: bool
    created_at: datetime
    updated_at: datetime


class PushAIOStreamsResult(BaseModel):
    template_id: uuid.UUID
    template_name: str
    updated_count: int
    failed_count: int
    errors: list[str] = Field(default_factory=list)


# --- Audit Log Schemas ---


class AuditLogOut(UTCBaseModel):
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
