from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    BillingCycle,
    BillingSettings,
    Customer,
    CustomerStatus,
    Payment,
    PaymentStatus,
    TorBoxPlanTier,
    VendorSnapshot,
)

PLAN_TIER_MSRP_CENTS: dict[str, int] = {
    TorBoxPlanTier.ESSENTIAL.value: 300,  # $3.00/mo
    TorBoxPlanTier.STANDARD.value: 500,   # $5.00/mo
    TorBoxPlanTier.PRO.value: 1000,       # $10.00/mo
}

CYCLE_MONTHS: dict[str, int] = {
    BillingCycle.MONTHLY.value: 1,
    BillingCycle.QUARTERLY.value: 3,
    BillingCycle.YEARLY.value: 12,
    BillingCycle.COMPED.value: 0,
}


def ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def add_calendar_months(dt: datetime, months: int) -> datetime:
    """Advance a UTC datetime by an exact number of calendar months."""
    base = ensure_utc(dt) or datetime.now(timezone.utc)
    if months <= 0:
        return base
    total_months = (base.month - 1) + months
    year = base.year + total_months // 12
    month = (total_months % 12) + 1
    max_day = calendar.monthrange(year, month)[1]
    day = min(base.day, max_day)
    return base.replace(year=year, month=month, day=day)


def cycle_to_months(billing_cycle: str) -> int:
    return CYCLE_MONTHS.get(billing_cycle, 1)


def advance_due_date(
    current_due: datetime | None,
    months: int,
    *,
    paid_at: datetime | None = None,
) -> datetime | None:
    """Advance next_payment_due_at by `months`.

    - If customer paid early (`current_due > paid_at`), extend from `current_due`.
    - If overdue or unset, start the new period from `paid_at`.
    """
    if months <= 0:
        return None
    ref = ensure_utc(paid_at) or datetime.now(timezone.utc)
    due = ensure_utc(current_due)
    anchor = due if (due is not None and due > ref) else ref
    return add_calendar_months(anchor, months)


def torbox_volume_discount_info(active_seats: int) -> tuple[int, int | None, int | None]:
    """Official TorBox Partner Account Reseller volume discount tiers.

    Returns (discount_percent, next_tier_seats_needed, next_tier_discount_percent):
      - 0-10 accounts:   0%
      - 11-50 accounts:  10%
      - 51-100 accounts: 20%
      - 101+ accounts:   30%
    """
    seats = max(0, active_seats)
    if seats <= 10:
        return 0, max(1, 11 - seats), 10
    if seats <= 50:
        return 10, 51 - seats, 20
    if seats <= 100:
        return 20, 101 - seats, 30
    return 30, None, None


@dataclass(frozen=True)
class TorBoxInvoiceEstimate:
    billable_seats: int
    seat_msrp_cents: int
    discount_percent: int
    effective_seat_cost_cents: int
    gross_cost_cents: int
    discount_cents: int
    estimated_invoice_cents: int
    next_tier_seats_needed: int | None
    next_tier_discount_percent: int | None


def calculate_torbox_invoice(active_seats: int, seat_msrp_cents: int) -> TorBoxInvoiceEstimate:
    seats = max(0, active_seats)
    msrp = max(0, seat_msrp_cents)
    discount_pct, next_needed, next_pct = torbox_volume_discount_info(seats)
    gross = seats * msrp
    discount = round(gross * discount_pct / 100)
    net = gross - discount
    effective_seat = round(msrp * (100 - discount_pct) / 100)
    return TorBoxInvoiceEstimate(
        billable_seats=seats,
        seat_msrp_cents=msrp,
        discount_percent=discount_pct,
        effective_seat_cost_cents=effective_seat,
        gross_cost_cents=gross,
        discount_cents=discount,
        estimated_invoice_cents=net,
        next_tier_seats_needed=next_needed,
        next_tier_discount_percent=next_pct,
    )


def effective_price_cents(customer: Customer, default_price_cents: int) -> int:
    if (
        customer.billing_cycle == BillingCycle.COMPED.value
        or customer.payment_status == PaymentStatus.COMPED.value
    ):
        return 0
    if customer.price_cents is not None:
        return max(0, customer.price_cents)
    return max(0, default_price_cents)


def customer_mrr_cents(customer: Customer, default_price_cents: int) -> int:
    """Normalized monthly recurring revenue in cents for one active paying customer."""
    if customer.status == CustomerStatus.REMOVED.value:
        return 0
    if (
        customer.billing_cycle == BillingCycle.COMPED.value
        or customer.payment_status == PaymentStatus.COMPED.value
    ):
        return 0
    price = effective_price_cents(customer, default_price_cents)
    months = cycle_to_months(customer.billing_cycle)
    if months <= 0:
        return 0
    return round(price / months)


def derive_effective_payment_status(
    customer: Customer,
    *,
    effective_customer_status: str | None = None,
    grace_period_days: int = 0,
    now: datetime | None = None,
) -> str:
    """Auto-detect overdue payment status once next_payment_due_at (+ grace) passes."""
    if (
        customer.billing_cycle == BillingCycle.COMPED.value
        or customer.payment_status == PaymentStatus.COMPED.value
    ):
        return PaymentStatus.COMPED.value

    status_val = effective_customer_status or customer.status
    if status_val == CustomerStatus.REMOVED.value:
        return customer.payment_status

    due = ensure_utc(customer.next_payment_due_at)
    if due is not None:
        ref_now = ensure_utc(now) or datetime.now(timezone.utc)
        cutoff = due + timedelta(days=max(0, grace_period_days))
        if ref_now > cutoff:
            return PaymentStatus.OVERDUE.value

    return customer.payment_status


def infer_tier_from_plan_name(plan_name: str | None) -> tuple[str, int]:
    lowered = (plan_name or "").lower()
    if "pro" in lowered:
        return TorBoxPlanTier.PRO.value, PLAN_TIER_MSRP_CENTS[TorBoxPlanTier.PRO.value]
    if "standard" in lowered:
        return TorBoxPlanTier.STANDARD.value, PLAN_TIER_MSRP_CENTS[TorBoxPlanTier.STANDARD.value]
    return TorBoxPlanTier.ESSENTIAL.value, PLAN_TIER_MSRP_CENTS[TorBoxPlanTier.ESSENTIAL.value]


async def get_or_create_billing_settings(db: AsyncSession) -> BillingSettings:
    res = await db.execute(select(BillingSettings).order_by(BillingSettings.id.asc()).limit(1))
    settings_row = res.scalar_one_or_none()
    if settings_row is not None:
        return settings_row

    # Infer initial TorBox plan tier from cached vendor snapshot if available
    snap_res = await db.execute(select(VendorSnapshot).order_by(VendorSnapshot.id.asc()).limit(1))
    snapshot = snap_res.scalar_one_or_none()
    tier, msrp = infer_tier_from_plan_name(snapshot.plan_name if snapshot else None)

    settings_row = BillingSettings(
        torbox_plan_tier=tier,
        torbox_seat_msrp_cents=msrp,
        default_customer_price_cents=500,
        currency="USD",
        snapshot_lead_days=7,
        grace_period_days=0,
    )
    db.add(settings_row)
    await db.flush()
    return settings_row


def compute_billing_overview(
    *,
    customers: list[tuple[Customer, str, str]],  # (customer, effective_status, effective_payment_status)
    payments: list[Payment],
    vendor: VendorSnapshot | None,
    billing_settings: BillingSettings,
    now: datetime | None = None,
) -> dict:
    """Compute MRR, collected this month, overdue totals, TorBox invoice estimate, and Net Profit."""
    ref_now = ensure_utc(now) or datetime.now(timezone.utc)
    month_start = ref_now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    due_soon_cutoff = ref_now + timedelta(days=7)

    mrr_cents = 0
    paying_customers_count = 0
    comped_customers_count = 0
    active_non_removed_count = 0
    overdue_count = 0
    pending_count = 0
    due_soon_count = 0
    unpaid_overdue_cents = 0

    for customer, eff_status, eff_pay_status in customers:
        if eff_status == CustomerStatus.REMOVED.value:
            continue
        active_non_removed_count += 1

        if eff_pay_status == PaymentStatus.COMPED.value:
            comped_customers_count += 1
            continue

        paying_customers_count += 1
        price = effective_price_cents(customer, billing_settings.default_customer_price_cents)
        mrr_cents += customer_mrr_cents(customer, billing_settings.default_customer_price_cents)

        if eff_pay_status == PaymentStatus.OVERDUE.value:
            overdue_count += 1
            unpaid_overdue_cents += price
        elif eff_pay_status == PaymentStatus.PENDING.value:
            pending_count += 1
            unpaid_overdue_cents += price

        due = ensure_utc(customer.next_payment_due_at)
        if (
            due is not None
            and eff_pay_status != PaymentStatus.OVERDUE.value
            and ref_now <= due <= due_soon_cutoff
        ):
            due_soon_count += 1

    collected_this_month_cents = 0
    collected_total_cents = 0
    for payment in payments:
        collected_total_cents += payment.amount_cents
        paid_at = ensure_utc(payment.paid_at)
        if paid_at is not None and paid_at >= month_start:
            collected_this_month_cents += payment.amount_cents

    # TorBox Partner invoices bill exact active seats at the 7-day-before-expiry snapshot
    billable_seats = (
        vendor.current_users
        if (vendor is not None and vendor.current_users > 0)
        else active_non_removed_count
    )
    invoice = calculate_torbox_invoice(billable_seats, billing_settings.torbox_seat_msrp_cents)

    potential_savings = 0
    if overdue_count > 0 and billable_seats > 0:
        pruned_invoice = calculate_torbox_invoice(
            max(0, billable_seats - overdue_count),
            billing_settings.torbox_seat_msrp_cents,
        )
        potential_savings = max(0, invoice.estimated_invoice_cents - pruned_invoice.estimated_invoice_cents)

    next_snapshot_at: datetime | None = None
    if vendor is not None and vendor.paid_until is not None:
        paid_until = ensure_utc(vendor.paid_until)
        if paid_until is not None:
            next_snapshot_at = paid_until - timedelta(days=max(0, billing_settings.snapshot_lead_days))

    return {
        "currency": billing_settings.currency,
        "mrr_cents": mrr_cents,
        "collected_this_month_cents": collected_this_month_cents,
        "collected_total_cents": collected_total_cents,
        "unpaid_overdue_cents": unpaid_overdue_cents,
        "paying_customers_count": paying_customers_count,
        "comped_customers_count": comped_customers_count,
        "overdue_count": overdue_count,
        "pending_count": pending_count,
        "due_soon_count": due_soon_count,
        "torbox_invoice": {
            "billable_seats": invoice.billable_seats,
            "seat_msrp_cents": invoice.seat_msrp_cents,
            "discount_percent": invoice.discount_percent,
            "effective_seat_cost_cents": invoice.effective_seat_cost_cents,
            "gross_cost_cents": invoice.gross_cost_cents,
            "discount_cents": invoice.discount_cents,
            "estimated_invoice_cents": invoice.estimated_invoice_cents,
            "next_tier_seats_needed": invoice.next_tier_seats_needed,
            "next_tier_discount_percent": invoice.next_tier_discount_percent,
        },
        "net_profit_mrr_cents": mrr_cents - invoice.estimated_invoice_cents,
        "net_profit_collected_cents": collected_this_month_cents - invoice.estimated_invoice_cents,
        "next_snapshot_at": next_snapshot_at,
        "potential_snapshot_savings_cents": potential_savings,
        "settings": billing_settings,
    }
