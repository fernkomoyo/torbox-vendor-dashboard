from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models import (
    AddonTemplate,
    AuditAction,
    AuditLog,
    Customer,
    CustomerStatus,
    TemplateType,
    VendorSnapshot,
    utcnow,
)
from app.schemas import CustomerOut
from app.services.billing import derive_effective_payment_status, effective_price_cents
from app.services.crypto import TokenCipher
from app.services.torbox_vendor import TorBoxAPIError, TorBoxVendorClient

logger = logging.getLogger(__name__)


def derive_customer_status(
    premium_expires_at: datetime | None,
    *,
    expiring_soon_days: int = 7,
    current_status: str | None = None,
) -> str:
    """Compute customer lifecycle status from TorBox premium_expires_at."""
    if current_status == CustomerStatus.REMOVED.value:
        return CustomerStatus.REMOVED.value
    if premium_expires_at is None:
        return CustomerStatus.ACTIVE.value

    now = datetime.now(timezone.utc)
    expires = (
        premium_expires_at
        if premium_expires_at.tzinfo is not None
        else premium_expires_at.replace(tzinfo=timezone.utc)
    )
    if expires <= now:
        return CustomerStatus.EXPIRED.value
    if expires <= now + timedelta(days=expiring_soon_days):
        return CustomerStatus.EXPIRING_SOON.value
    return CustomerStatus.ACTIVE.value


def serialize_customer(
    customer: Customer,
    *,
    default_price_cents: int = 500,
    grace_period_days: int = 0,
    effective_status: str | None = None,
) -> CustomerOut:
    status_val = effective_status or customer.status
    eff_payment_status = derive_effective_payment_status(
        customer,
        effective_customer_status=status_val,
        grace_period_days=grace_period_days,
    )
    eff_price = effective_price_cents(customer, default_price_cents)
    return CustomerOut(
        id=customer.id,
        full_name=customer.full_name,
        email=customer.email,
        torbox_auth_id=customer.torbox_auth_id,
        has_api_token=bool(customer.encrypted_torbox_api_token),
        stremio_email=customer.stremio_email,
        has_stremio_password=bool(customer.encrypted_stremio_password),
        stremio_addons_synced_at=customer.stremio_addons_synced_at,
        stremio_synced_addons=list(customer.stremio_synced_addons or []),
        stremio_notes=customer.stremio_notes,
        aiostreams_uuid=customer.aiostreams_uuid,
        aiostreams_instance_url=customer.aiostreams_instance_url,
        aiostreams_manifest_url=customer.aiostreams_manifest_url,
        has_aiostreams_profile=bool(customer.aiostreams_uuid and customer.aiostreams_manifest_url),
        plan_name=customer.plan_name,
        status=status_val,
        premium_expires_at=customer.premium_expires_at,
        payment_status=eff_payment_status,
        billing_cycle=customer.billing_cycle,
        price_cents=customer.price_cents,
        effective_price_cents=eff_price,
        payment_method=customer.payment_method,
        next_payment_due_at=customer.next_payment_due_at,
        notes=customer.notes,
        created_at=customer.created_at,
        updated_at=customer.updated_at,
    )


async def record_audit_log(
    db: AsyncSession,
    *,
    action: AuditAction,
    actor: str,
    target_customer_id: uuid.UUID | None = None,
    target_email: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    # Defense-in-depth: strip any accidental secret keys before saving audit details
    safe_details: dict[str, Any] | None = None
    if details:
        forbidden = {
            "api_token",
            "token",
            "password",
            "generated_password",
            "stremio_password",
            "auth_key",
            "vendor_token",
        }
        safe_details = {k: v for k, v in details.items() if k.lower() not in forbidden}

    entry = AuditLog(
        action=action.value,
        actor=actor,
        target_customer_id=target_customer_id,
        target_email=target_email,
        details=safe_details,
    )
    db.add(entry)
    return entry


async def ensure_default_templates(db: AsyncSession, settings: Settings) -> None:
    """Seed default Stremio addon templates once if the table is empty."""
    existing = await db.execute(select(AddonTemplate).limit(1))
    if existing.scalar_one_or_none() is not None:
        return

    templates = [
        AddonTemplate(
            name="Torrentio (TorBox)",
            description="Torrentio Stremio addon using the customer's TorBox API key directly in the manifest URL.",
            template_type=TemplateType.URL_TEMPLATE.value,
            url_template="https://torrentio.strem.fun/sort=qualitysize|torbox={api_token}/manifest.json",
            is_default=True,
        ),
        AddonTemplate(
            name="TorBox Official Stremio Addon",
            description="Official TorBox Stremio addon manifest URL template.",
            template_type=TemplateType.URL_TEMPLATE.value,
            url_template="https://stremio.torbox.app/{api_token}/manifest.json",
            is_default=False,
        ),
    ]
    db.add_all(templates)
    await db.commit()


async def sync_with_torbox(
    db: AsyncSession,
    *,
    torbox_client: TorBoxVendorClient,
    cipher: TokenCipher | None,
    settings: Settings,
    actor: str,
    backfill_missing_tokens: bool = False,
) -> dict[str, Any]:
    """
    Safely synchronize local database cache with TorBox Vendors API within rate limits.

    Steps:
      1. GET /v1/api/vendors/account -> update vendor_snapshot
      2. GET /v1/api/vendors/getaccounts -> upsert customers & compute status
      3. Mark previously linked customers missing from TorBox as `removed`
      4. Optionally backfill missing encrypted api_tokens via rate-limited getaccount calls
      5. Log SYNC_COMPLETED in audit_logs
    """
    vendor_info = await torbox_client.get_vendor_account()
    torbox_accounts = await torbox_client.get_vendor_accounts()

    now = utcnow()
    snapshot_res = await db.execute(select(VendorSnapshot).order_by(VendorSnapshot.id.asc()).limit(1))
    snapshot = snapshot_res.scalar_one_or_none()
    if snapshot is None:
        snapshot = VendorSnapshot()
        db.add(snapshot)

    snapshot.vendor_id = vendor_info.vendor_id
    snapshot.vendor_email = vendor_info.vendor_email
    snapshot.vendor_status = vendor_info.vendor_status
    snapshot.plan_name = vendor_info.plan_name
    snapshot.users_allowed = vendor_info.users_allowed
    snapshot.current_users = vendor_info.current_users
    snapshot.can_register_new = vendor_info.can_register_new
    snapshot.can_generate_vouchers = vendor_info.can_generate_vouchers
    snapshot.paid_until = vendor_info.paid_until
    snapshot.raw_metadata = vendor_info.raw
    snapshot.last_synced_at = now

    existing_res = await db.execute(select(Customer))
    existing_customers = list(existing_res.scalars().all())
    by_auth_id = {c.torbox_auth_id: c for c in existing_customers if c.torbox_auth_id}
    by_email = {c.email.lower(): c for c in existing_customers}

    created_count = 0
    updated_count = 0
    tokens_backfilled = 0
    seen_customer_ids: set[uuid.UUID] = set()

    for remote in torbox_accounts:
        if not remote.email:
            continue

        customer = (
            by_auth_id.get(remote.auth_id) if remote.auth_id else None
        ) or by_email.get(remote.email.lower())

        derived_status = derive_customer_status(
            remote.premium_expires_at,
            expiring_soon_days=settings.expiring_soon_days,
        )

        if customer is None:
            fallback_name = remote.email.split("@")[0].replace(".", " ").replace("_", " ").title()
            customer = Customer(
                full_name=fallback_name,
                email=remote.email.lower(),
                torbox_auth_id=remote.auth_id,
                plan_name=remote.plan_name or vendor_info.plan_name,
                status=derived_status,
                premium_expires_at=remote.premium_expires_at or vendor_info.paid_until,
                payment_status="paid",
            )
            db.add(customer)
            await db.flush()
            created_count += 1
        else:
            customer.torbox_auth_id = remote.auth_id or customer.torbox_auth_id
            customer.plan_name = remote.plan_name or customer.plan_name
            customer.premium_expires_at = remote.premium_expires_at or customer.premium_expires_at
            customer.status = derived_status
            updated_count += 1

        if remote.api_token and cipher is not None:
            customer.encrypted_torbox_api_token = cipher.encrypt(remote.api_token)
            tokens_backfilled += 1
        elif (
            backfill_missing_tokens
            and not customer.encrypted_torbox_api_token
            and customer.torbox_auth_id
            and cipher is not None
        ):
            try:
                detail = await torbox_client.get_vendor_account_by_id(customer.torbox_auth_id)
                if detail.api_token:
                    customer.encrypted_torbox_api_token = cipher.encrypt(detail.api_token)
                    tokens_backfilled += 1
            except TorBoxAPIError as exc:
                logger.warning(
                    "Could not backfill api_token for %s (%s): %s",
                    customer.email,
                    customer.torbox_auth_id,
                    exc,
                )

        seen_customer_ids.add(customer.id)

    marked_removed = 0
    for customer in existing_customers:
        if (
            customer.torbox_auth_id
            and customer.id not in seen_customer_ids
            and customer.status != CustomerStatus.REMOVED.value
        ):
            customer.status = CustomerStatus.REMOVED.value
            marked_removed += 1

    await record_audit_log(
        db,
        action=AuditAction.SYNC_COMPLETED,
        actor=actor,
        details={
            "vendor_status": vendor_info.vendor_status,
            "synced_accounts": len(torbox_accounts),
            "created_customers": created_count,
            "updated_customers": updated_count,
            "marked_removed": marked_removed,
            "tokens_backfilled": tokens_backfilled,
        },
    )

    await db.commit()
    await db.refresh(snapshot)

    return {
        "vendor": snapshot,
        "synced_accounts": len(torbox_accounts),
        "created_customers": created_count,
        "updated_customers": updated_count,
        "marked_removed": marked_removed,
        "tokens_backfilled": tokens_backfilled,
        "synced_at": now,
    }
