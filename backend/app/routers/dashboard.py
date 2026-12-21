from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.database import get_db
from app.deps import get_current_admin, get_optional_token_cipher, get_torbox_client
from app.models import Customer, CustomerStatus, PaymentStatus, VendorSnapshot
from app.schemas import AdminUser, DashboardOverviewOut, SyncResultOut, VendorSnapshotOut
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

    active_count = 0
    expiring_soon_count = 0
    expired_count = 0
    removed_count = 0
    unpaid_count = 0

    for customer in customers:
        effective_status = derive_customer_status(
            customer.premium_expires_at,
            expiring_soon_days=settings.expiring_soon_days,
            current_status=customer.status,
        )
        if effective_status == CustomerStatus.REMOVED.value:
            removed_count += 1
        elif effective_status == CustomerStatus.EXPIRED.value:
            expired_count += 1
        elif effective_status == CustomerStatus.EXPIRING_SOON.value:
            expiring_soon_count += 1
            active_count += 1
        else:
            active_count += 1

        if effective_status != CustomerStatus.REMOVED.value and customer.payment_status in {
            PaymentStatus.PENDING.value,
            PaymentStatus.OVERDUE.value,
        }:
            unpaid_count += 1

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
