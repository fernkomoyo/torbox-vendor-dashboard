from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_admin
from app.models import AuditAction, TorBoxPlanTier
from app.schemas import AdminUser, BillingSettingsOut, BillingSettingsUpdate
from app.services.billing import PLAN_TIER_MSRP_CENTS, get_or_create_billing_settings
from app.services.sync_service import record_audit_log

router = APIRouter(prefix="/api/billing", tags=["billing"])


@router.get("/settings", response_model=BillingSettingsOut)
async def get_billing_settings(
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
) -> BillingSettingsOut:
    _ = admin
    row = await get_or_create_billing_settings(db)
    await db.commit()
    await db.refresh(row)
    return BillingSettingsOut.model_validate(row)


@router.patch("/settings", response_model=BillingSettingsOut)
async def update_billing_settings(
    payload: BillingSettingsUpdate,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
) -> BillingSettingsOut:
    row = await get_or_create_billing_settings(db)
    changes: dict[str, object] = {}

    if payload.torbox_plan_tier is not None:
        row.torbox_plan_tier = payload.torbox_plan_tier.value
        changes["torbox_plan_tier"] = row.torbox_plan_tier
        # Auto-set standard MSRP for official TorBox tiers unless caller explicitly sent a custom MSRP
        if (
            payload.torbox_plan_tier != TorBoxPlanTier.CUSTOM
            and payload.torbox_seat_msrp_cents is None
        ):
            row.torbox_seat_msrp_cents = PLAN_TIER_MSRP_CENTS[payload.torbox_plan_tier.value]
            changes["torbox_seat_msrp_cents"] = row.torbox_seat_msrp_cents

    if payload.torbox_seat_msrp_cents is not None:
        row.torbox_seat_msrp_cents = payload.torbox_seat_msrp_cents
        changes["torbox_seat_msrp_cents"] = row.torbox_seat_msrp_cents

    if payload.default_customer_price_cents is not None:
        row.default_customer_price_cents = payload.default_customer_price_cents
        changes["default_customer_price_cents"] = row.default_customer_price_cents

    if payload.currency is not None:
        row.currency = payload.currency.strip().upper()
        changes["currency"] = row.currency

    if payload.snapshot_lead_days is not None:
        row.snapshot_lead_days = payload.snapshot_lead_days
        changes["snapshot_lead_days"] = row.snapshot_lead_days

    if payload.grace_period_days is not None:
        row.grace_period_days = payload.grace_period_days
        changes["grace_period_days"] = row.grace_period_days

    if changes:
        await record_audit_log(
            db,
            action=AuditAction.BILLING_SETTINGS_UPDATED,
            actor=admin.email,
            details=changes,
        )

    await db.commit()
    await db.refresh(row)
    return BillingSettingsOut.model_validate(row)
