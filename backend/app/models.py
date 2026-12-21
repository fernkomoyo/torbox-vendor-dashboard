from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CustomerStatus(StrEnum):
    ACTIVE = "active"
    EXPIRING_SOON = "expiring_soon"
    EXPIRED = "expired"
    REMOVED = "removed"


class PaymentStatus(StrEnum):
    PAID = "paid"
    PENDING = "pending"
    OVERDUE = "overdue"
    COMPED = "comped"


class BillingCycle(StrEnum):
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    YEARLY = "yearly"
    COMPED = "comped"


class PaymentMethod(StrEnum):
    ZELLE = "zelle"
    VENMO = "venmo"
    CASHAPP = "cashapp"
    PAYPAL = "paypal"
    APPLE_PAY = "apple_pay"
    CASH = "cash"
    OTHER = "other"


class TorBoxPlanTier(StrEnum):
    ESSENTIAL = "essential"
    STANDARD = "standard"
    PRO = "pro"
    CUSTOM = "custom"


class AuditAction(StrEnum):
    USER_REGISTERED = "USER_REGISTERED"
    USER_REMOVED = "USER_REMOVED"
    TOKEN_FETCHED = "TOKEN_FETCHED"
    ADDON_URL_GENERATED = "ADDON_URL_GENERATED"
    SYNC_COMPLETED = "SYNC_COMPLETED"
    CUSTOMER_UPDATED = "CUSTOMER_UPDATED"
    TEMPLATE_UPDATED = "TEMPLATE_UPDATED"
    AIOSTREAMS_PROVISIONED = "AIOSTREAMS_PROVISIONED"
    AIOSTREAMS_UPDATED = "AIOSTREAMS_UPDATED"
    AIOSTREAMS_DELETED = "AIOSTREAMS_DELETED"
    PAYMENT_RECORDED = "PAYMENT_RECORDED"
    PAYMENT_DELETED = "PAYMENT_DELETED"
    BILLING_SETTINGS_UPDATED = "BILLING_SETTINGS_UPDATED"
    STREMIO_PASSWORD_REVEALED = "STREMIO_PASSWORD_REVEALED"
    STREMIO_ACCOUNT_REGISTERED = "STREMIO_ACCOUNT_REGISTERED"
    STREMIO_ADDONS_SYNCED = "STREMIO_ADDONS_SYNCED"
    MESSAGE_SETTINGS_UPDATED = "MESSAGE_SETTINGS_UPDATED"


class TemplateType(StrEnum):
    URL_TEMPLATE = "url_template"
    AIOSTREAMS_CONFIG = "aiostreams_config"
    STATIC_URL = "static_url"


class VendorSnapshot(Base):
    """Caches TorBox vendor account status and pool capacity in PostgreSQL/Supabase."""

    __tablename__ = "vendor_snapshot"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vendor_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    vendor_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    vendor_status: Mapped[str] = mapped_column(String(64), default="unknown", nullable=False)
    plan_name: Mapped[str] = mapped_column(String(128), default="Unknown", nullable=False)
    users_allowed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    current_users: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    can_register_new: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    can_generate_vouchers: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    paid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    raw_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    last_synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Customer(Base):
    """Managed TorBox + Stremio customer record."""

    __tablename__ = "customers"
    __table_args__ = (
        Index("ix_customers_status", "status"),
        Index("ix_customers_payment_status", "payment_status"),
        Index("ix_customers_premium_expires_at", "premium_expires_at"),
        Index("ix_customers_next_payment_due_at", "next_payment_due_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    torbox_auth_id: Mapped[str | None] = mapped_column(
        String(255), unique=True, nullable=True, index=True
    )
    # Fernet-encrypted TorBox user api_token. Never serialized directly to frontend.
    encrypted_torbox_api_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    stremio_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Fernet-encrypted Stremio password for white-glove managed accounts. Never serialized in lists.
    encrypted_stremio_password: Mapped[str | None] = mapped_column(Text, nullable=True)
    stremio_addons_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    stremio_synced_addons: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    stremio_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # AIOStreams v2 per-customer server profile (UUID + Fernet-encrypted config password)
    aiostreams_uuid: Mapped[str | None] = mapped_column(String(128), nullable=True)
    aiostreams_instance_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    encrypted_aiostreams_password: Mapped[str | None] = mapped_column(Text, nullable=True)
    aiostreams_manifest_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    plan_name: Mapped[str] = mapped_column(String(128), default="Vendor Pool", nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default=CustomerStatus.ACTIVE.value, nullable=False
    )
    premium_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    payment_status: Mapped[str] = mapped_column(
        String(32), default=PaymentStatus.PENDING.value, nullable=False
    )
    billing_cycle: Mapped[str] = mapped_column(
        String(32), default=BillingCycle.MONTHLY.value, nullable=False
    )
    price_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payment_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    next_payment_due_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    audit_logs: Mapped[list[AuditLog]] = relationship(
        "AuditLog", back_populates="customer", passive_deletes=True
    )
    payments: Mapped[list[Payment]] = relationship(
        "Payment",
        back_populates="customer",
        cascade="all, delete-orphan",
        order_by="Payment.paid_at.desc()",
    )


class Payment(Base):
    """Per-customer payment ledger entry."""

    __tablename__ = "payments"
    __table_args__ = (
        Index("ix_payments_customer_id", "customer_id"),
        Index("ix_payments_paid_at", "paid_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    payment_method: Mapped[str] = mapped_column(
        String(32), default=PaymentMethod.ZELLE.value, nullable=False
    )
    paid_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    period_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    customer: Mapped[Customer] = relationship("Customer", back_populates="payments")


class BillingSettings(Base):
    """Singleton table storing TorBox Partner pricing tier and reseller billing defaults."""

    __tablename__ = "billing_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    torbox_plan_tier: Mapped[str] = mapped_column(
        String(32), default=TorBoxPlanTier.ESSENTIAL.value, nullable=False
    )
    torbox_seat_msrp_cents: Mapped[int] = mapped_column(Integer, default=300, nullable=False)
    default_customer_price_cents: Mapped[int] = mapped_column(Integer, default=500, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="USD", nullable=False)
    snapshot_lead_days: Mapped[int] = mapped_column(Integer, default=7, nullable=False)
    grace_period_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class MessageSettings(Base):
    """Singleton table storing customizable welcome/renewal templates and payment handles."""

    __tablename__ = "message_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    service_name: Mapped[str] = mapped_column(String(128), default="Stremio", nullable=False)
    zelle_handle: Mapped[str | None] = mapped_column(String(255), nullable=True)
    venmo_handle: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cashapp_handle: Mapped[str | None] = mapped_column(String(255), nullable=True)
    paypal_handle: Mapped[str | None] = mapped_column(String(255), nullable=True)
    apple_pay_handle: Mapped[str | None] = mapped_column(String(255), nullable=True)
    welcome_template: Mapped[str] = mapped_column(Text, nullable=False)
    renewal_template: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class AddonTemplate(Base):
    """Configurable Stremio addon templates: URL templates ({api_token}) or AIOStreams v2 JSON configs."""

    __tablename__ = "addon_templates"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    template_type: Mapped[str] = mapped_column(
        String(32), default=TemplateType.URL_TEMPLATE.value, nullable=False
    )
    # For url_template: full manifest URL with {api_token}.
    # For aiostreams_config: AIOStreams instance base URL (e.g. https://aiostreamsfortheweebs.midnightignite.me).
    url_template: Mapped[str] = mapped_column(Text, nullable=False)
    config_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class AuditLog(Base):
    """Immutable audit log of provisioning, token access, sync, and removal events."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_action", "action"),
        Index("ix_audit_logs_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(255), nullable=False)
    target_customer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    target_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    customer: Mapped[Customer | None] = relationship("Customer", back_populates="audit_logs")
