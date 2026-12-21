from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.database import get_db
from app.deps import get_current_admin, get_optional_token_cipher, get_torbox_client
from app.models import Customer, CustomerStatus, Payment, PaymentStatus, VendorSnapshot
from app.schemas import (
    AdminUser,
    BillingOverviewOut,
    BillingSettingsOut,
    DashboardOverviewOut,
    SyncResultOut,
    TorBoxInvoiceEstimateOut,
    VendorSnapshotOut,
)
from app.services.billing import (
    compute_billing_overview,
    derive_effective_payment_status,
    get_or_create_billing_settings,
)
from app.services.crypto import TokenCipher
from app.services.rate_limiter import HourlyRateLimitExceeded
from app.services.sync_service import derive_customer_status, sync_with_torbox
from app.services.torbox_vendor import TorBoxAPIError, TorBoxVendorClient

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard/overview", response_model=DashboardOverviewOut)
async def get_dashboard_overview(
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    torbox_client: TorBoxVendorClient = Depends(get_torbox_client),
    settings: Settings = Depends(get_settings),
) -> DashboardOverviewOut:
    """Read overview metrics from PostgreSQL/Supabase cache (never polls TorBox directly)."""
    _ = admin
    snapshot_res = await db.execute(select(VendorSnapshot).order_by(VendorSnapshot.id.asc()).limit(1))
    snapshot = snapshot_res.scalar_one_or_none()

    customers_res = await db.execute(select(Customer))
    customers = list(customers_res.scalars().all())

    payments_res = await db.execute(select(Payment))
    payments = list(payments_res.scalars().all())

    billing_settings = await get_or_create_billing_settings(db)
    await db.commit()
    await db.refresh(billing_settings)

    active_count = 0
    expiring_soon_count = 0
    expired_count = 0
    removed_count = 0
    unpaid_count = 0
    enriched_customers: list[tuple[Customer, str, str]] = []

    for customer in customers:
        effective_status = derive_customer_status(
            customer.premium_expires_at,
            expiring_soon_days=settings.expiring_soon_days,
            current_status=customer.status,
        )
        effective_payment = derive_effective_payment_status(
            customer,
            effective_customer_status=effective_status,
            grace_period_days=billing_settings.grace_period_days,
        )
        enriched_customers.append((customer, effective_status, effective_payment))

        if effective_status == CustomerStatus.REMOVED.value:
            removed_count += 1
        elif effective_status == CustomerStatus.EXPIRED.value:
            expired_count += 1
        elif effective_status == CustomerStatus.EXPIRING_SOON.value:
            expiring_soon_count += 1
            active_count += 1
        else:
            active_count += 1

        if effective_status != CustomerStatus.REMOVED.value and effective_payment in {
            PaymentStatus.PENDING.value,
            PaymentStatus.OVERDUE.value,
        }:
            unpaid_count += 1

    billing_data = compute_billing_overview(
        customers=enriched_customers,
        payments=payments,
        vendor=snapshot,
        billing_settings=billing_settings,
    )
    billing_out = BillingOverviewOut(
        currency=billing_data["currency"],
        mrr_cents=billing_data["mrr_cents"],
        collected_this_month_cents=billing_data["collected_this_month_cents"],
        collected_total_cents=billing_data["collected_total_cents"],
        unpaid_overdue_cents=billing_data["unpaid_overdue_cents"],
        paying_customers_count=billing_data["paying_customers_count"],
        comped_customers_count=billing_data["comped_customers_count"],
        overdue_count=billing_data["overdue_count"],
        pending_count=billing_data["pending_count"],
        due_soon_count=billing_data["due_soon_count"],
        torbox_invoice=TorBoxInvoiceEstimateOut(**billing_data["torbox_invoice"]),
        net_profit_mrr_cents=billing_data["net_profit_mrr_cents"],
        net_profit_collected_cents=billing_data["net_profit_collected_cents"],
        next_snapshot_at=billing_data["next_snapshot_at"],
        potential_snapshot_savings_cents=billing_data["potential_snapshot_savings_cents"],
        settings=BillingSettingsOut.model_validate(billing_settings),
    )

    return DashboardOverviewOut(
        vendor=VendorSnapshotOut.model_validate(snapshot) if snapshot else None,
        total_customers=len(customers),
        active_customers=active_count,
        expiring_soon_count=expiring_soon_count,
        expired_count=expired_count,
        removed_count=removed_count,
        unpaid_count=unpaid_count,
        expiring_soon_days=settings.expiring_soon_days,
        rate_limiter=torbox_client.rate_limiter.snapshot(),
        mock_mode=settings.torbox_mock_mode,
        billing=billing_out,
    )


@router.post("/sync", response_model=SyncResultOut)
async def trigger_sync(
    backfill_tokens: bool = Query(
        default=False,
        description="If true, also calls /getaccount (rate-limited at 1.1s/req) for customers missing stored API tokens.",
    ),
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    torbox_client: TorBoxVendorClient = Depends(get_torbox_client),
    cipher: TokenCipher | None = Depends(get_optional_token_cipher),
    settings: Settings = Depends(get_settings),
) -> SyncResultOut:
    """Explicit sync endpoint to refresh local PostgreSQL/Supabase cache safely within TorBox rate limits."""
    try:
        result = await sync_with_torbox(
            db,
            torbox_client=torbox_client,
            cipher=cipher,
            settings=settings,
            actor=admin.email,
            backfill_missing_tokens=backfill_tokens,
        )
    except HourlyRateLimitExceeded as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except TorBoxAPIError as exc:
        raise HTTPException(
            status_code=exc.status_code if exc.status_code and 400 <= exc.status_code < 500 else status.HTTP_502_BAD_GATEWAY,
            detail=f"TorBox sync failed: {exc}",
        ) from exc

    return SyncResultOut(
        vendor=VendorSnapshotOut.model_validate(result["vendor"]),
        synced_accounts=result["synced_accounts"],
        created_customers=result["created_customers"],
        updated_customers=result["updated_customers"],
        marked_removed=result["marked_removed"],
        tokens_backfilled=result["tokens_backfilled"],
        synced_at=result["synced_at"],
    )
