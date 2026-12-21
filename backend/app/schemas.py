from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_serializer, field_validator, model_validator

from app.models import (
    AuditAction,
    BillingCycle,
    CustomerStatus,
    PaymentMethod,
    PaymentStatus,
    TemplateType,
    TorBoxPlanTier,
)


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


class BillingSettingsOut(UTCBaseModel):
    model_config = ConfigDict(from_attributes=True)

    torbox_plan_tier: str
    torbox_seat_msrp_cents: int
    default_customer_price_cents: int
    currency: str
    snapshot_lead_days: int
    grace_period_days: int
    updated_at: datetime | None = None


class BillingSettingsUpdate(BaseModel):
    torbox_plan_tier: TorBoxPlanTier | None = None
    torbox_seat_msrp_cents: int | None = Field(default=None, ge=0, le=100_000)
    default_customer_price_cents: int | None = Field(default=None, ge=0, le=1_000_000)
    currency: str | None = Field(default=None, min_length=3, max_length=8)
    snapshot_lead_days: int | None = Field(default=None, ge=0, le=30)
    grace_period_days: int | None = Field(default=None, ge=0, le=30)


class TorBoxInvoiceEstimateOut(BaseModel):
    billable_seats: int
    seat_msrp_cents: int
    discount_percent: int
    effective_seat_cost_cents: int
    gross_cost_cents: int
    discount_cents: int
    estimated_invoice_cents: int
    next_tier_seats_needed: int | None = None
    next_tier_discount_percent: int | None = None


class BillingOverviewOut(UTCBaseModel):
    currency: str = "USD"
    mrr_cents: int
    collected_this_month_cents: int
    collected_total_cents: int
    unpaid_overdue_cents: int
    paying_customers_count: int
    comped_customers_count: int
    overdue_count: int
    pending_count: int
    due_soon_count: int
    torbox_invoice: TorBoxInvoiceEstimateOut
    net_profit_mrr_cents: int
    net_profit_collected_cents: int
    next_snapshot_at: datetime | None = None
    potential_snapshot_savings_cents: int = 0
    settings: BillingSettingsOut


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
    billing: BillingOverviewOut | None = None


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
    has_stremio_password: bool = False
    stremio_addons_synced_at: datetime | None = None
    stremio_synced_addons: list[str] = Field(default_factory=list)
    stremio_notes: str | None = None
    aiostreams_uuid: str | None = None
    aiostreams_instance_url: str | None = None
    aiostreams_manifest_url: str | None = None
    has_aiostreams_profile: bool = False
    plan_name: str
    status: str
    premium_expires_at: datetime | None = None
    payment_status: str
    billing_cycle: str = BillingCycle.MONTHLY.value
    price_cents: int | None = None
    effective_price_cents: int = 0
    payment_method: str | None = None
    next_payment_due_at: datetime | None = None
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
    stremio_password: str | None = Field(default=None, max_length=255)
    stremio_notes: str | None = Field(default=None, max_length=2000)
    payment_status: PaymentStatus = PaymentStatus.PAID
    billing_cycle: BillingCycle = BillingCycle.MONTHLY
    price_cents: int | None = Field(default=None, ge=0, le=1_000_000)
    payment_method: PaymentMethod | None = None
    next_payment_due_at: datetime | None = None
    record_initial_payment: bool = True
    notes: str | None = Field(default=None, max_length=2000)
    template_id: uuid.UUID | None = None

    @field_validator("stremio_email", "stremio_password", "payment_method", mode="before")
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
    stremio_password: str | None = Field(default=None, max_length=255)
    stremio_notes: str | None = Field(default=None, max_length=2000)
    payment_status: PaymentStatus | None = None
    billing_cycle: BillingCycle | None = None
    price_cents: int | None = Field(default=None, ge=0, le=1_000_000)
    payment_method: PaymentMethod | None = None
    next_payment_due_at: datetime | None = None
    status: CustomerStatus | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("stremio_email", "stremio_password", "payment_method", mode="before")
    @classmethod
    def empty_string_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


# --- Managed Stremio & Messaging Schemas ---


class RevealStremioPasswordResponse(BaseModel):
    customer_id: uuid.UUID
    stremio_email: str
    stremio_password: str
    warning: str = "Stremio password reveal logged to audit trail."


class StremioRegisterRequest(BaseModel):
    stremio_email: EmailStr | None = None
    stremio_password: str | None = Field(default=None, min_length=6, max_length=255)

    @field_validator("stremio_email", "stremio_password", mode="before")
    @classmethod
    def empty_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class StremioRegisterResponse(BaseModel):
    customer: CustomerOut
    stremio_email: str
    stremio_password: str
    detail: str


class StremioSyncAddonsRequest(BaseModel):
    template_ids: list[uuid.UUID] = Field(min_length=1)
    stremio_email: EmailStr | None = None
    stremio_password: str | None = Field(default=None, max_length=255)
    auto_register_if_missing: bool = True
    remove_watchhub: bool = True
    patch_cinemeta: bool = False
    force_update_aiostreams: bool = False

    @field_validator("stremio_email", "stremio_password", mode="before")
    @classmethod
    def empty_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class StremioSyncAddonsResponse(BaseModel):
    customer: CustomerOut
    stremio_email: str
    account_registered: bool = False
    generated_stremio_password: str | None = None
    synced_addons: list[str]
    total_addons_on_account: int
    detail: str


class MessageSettingsOut(UTCBaseModel):
    model_config = ConfigDict(from_attributes=True)

    service_name: str
    zelle_handle: str | None = None
    venmo_handle: str | None = None
    cashapp_handle: str | None = None
    paypal_handle: str | None = None
    apple_pay_handle: str | None = None
    welcome_template: str
    renewal_template: str
    updated_at: datetime | None = None


class MessageSettingsUpdate(BaseModel):
    service_name: str | None = Field(default=None, min_length=1, max_length=128)
    zelle_handle: str | None = Field(default=None, max_length=255)
    venmo_handle: str | None = Field(default=None, max_length=255)
    cashapp_handle: str | None = Field(default=None, max_length=255)
    paypal_handle: str | None = Field(default=None, max_length=255)
    apple_pay_handle: str | None = Field(default=None, max_length=255)
    welcome_template: str | None = Field(default=None, min_length=1, max_length=4000)
    renewal_template: str | None = Field(default=None, min_length=1, max_length=4000)


class RenderedMessageResponse(BaseModel):
    customer_id: uuid.UUID
    message_type: str
    message: str
    has_stremio_password: bool = False
    missing_fields: list[str] = Field(default_factory=list)


# --- Payment Ledger Schemas ---


class PaymentCreateRequest(BaseModel):
    amount_cents: int | None = Field(default=None, ge=0, le=1_000_000)
    payment_method: PaymentMethod | None = None
    paid_at: datetime | None = None
    period_months: int | None = Field(default=None, ge=0, le=60)
    advance_due_date: bool = True
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("payment_method", mode="before")
    @classmethod
    def empty_method_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class PaymentOut(UTCBaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    amount_cents: int
    payment_method: str
    paid_at: datetime
    period_months: int | None = None
    notes: str | None = None
    recorded_by: str
    created_at: datetime


class PaymentRecordResponse(BaseModel):
    payment: PaymentOut
    customer: CustomerOut


class CustomerPaymentsOut(BaseModel):
    items: list[PaymentOut]
    total_count: int
    total_paid_cents: int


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
        elif self.template_type == TemplateType.STATIC_URL:
            if not trimmed.endswith("manifest.json"):
                raise ValueError("Static shared addon URL should end with /manifest.json.")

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
