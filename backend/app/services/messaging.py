from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BillingCycle, Customer, MessageSettings, PaymentMethod
from app.services.billing import effective_price_cents, ensure_utc

DEFAULT_WELCOME_TEMPLATE = (
    "Hey {first_name}! Your {service_name} account is ready to watch 🎬\n\n"
    "1. Download the Stremio app on your TV, Firestick, Apple TV, or phone\n"
    "2. Sign in with:\n"
    "   • Email: {stremio_email}\n"
    "   • Password: {stremio_password}\n\n"
    "Everything is already set up — just sign in and press play!\n"
    "Plan: {price}/{cycle_short} · Next renewal: {next_due_date}"
)

DEFAULT_RENEWAL_TEMPLATE = (
    "Hey {first_name}! Quick reminder that your {service_name} plan ({price}/{cycle_short}) "
    "is {due_status} ({next_due_date}).\n\n"
    "You can send {price} via {payment_handle}.\n\n"
    "Let me know once sent and I'll keep everything running smoothly!"
)

_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")

_CYCLE_SHORT = {
    BillingCycle.MONTHLY.value: "mo",
    BillingCycle.QUARTERLY.value: "quarter",
    BillingCycle.YEARLY.value: "yr",
    BillingCycle.COMPED.value: "comped",
}

_METHOD_LABELS = {
    PaymentMethod.ZELLE.value: "Zelle",
    PaymentMethod.VENMO.value: "Venmo",
    PaymentMethod.CASHAPP.value: "Cash App",
    PaymentMethod.PAYPAL.value: "PayPal",
    PaymentMethod.APPLE_PAY.value: "Apple Pay",
    PaymentMethod.CASH.value: "Cash",
    PaymentMethod.OTHER.value: "Other",
}


async def get_or_create_message_settings(db: AsyncSession) -> MessageSettings:
    res = await db.execute(select(MessageSettings).order_by(MessageSettings.id.asc()).limit(1))
    row = res.scalar_one_or_none()
    if row is not None:
        return row

    row = MessageSettings(
        service_name="Stremio",
        welcome_template=DEFAULT_WELCOME_TEMPLATE,
        renewal_template=DEFAULT_RENEWAL_TEMPLATE,
    )
    db.add(row)
    await db.flush()
    return row


def _format_money(cents: int, currency: str = "USD") -> str:
    symbol = "$" if currency.upper() == "USD" else f"{currency.upper()} "
    dollars = cents / 100
    if cents % 100 == 0:
        return f"{symbol}{int(dollars)}"
    return f"{symbol}{dollars:.2f}"


def _format_date(dt: datetime | None) -> str:
    if dt is None:
        return "Not set"
    aware = ensure_utc(dt)
    assert aware is not None
    return aware.strftime("%b %-d, %Y")


def _due_status_phrase(next_due: datetime | None, now: datetime | None = None) -> str:
    if next_due is None:
        return "due soon"
    ref_now = ensure_utc(now) or datetime.now(timezone.utc)
    aware_due = ensure_utc(next_due)
    assert aware_due is not None
    diff_days = (aware_due.date() - ref_now.date()).days
    if diff_days < 0:
        days_ago = abs(diff_days)
        return f"overdue by {days_ago} {'day' if days_ago == 1 else 'days'}"
    if diff_days == 0:
        return "due today"
    if diff_days == 1:
        return "due tomorrow"
    return f"due in {diff_days} days"


def _resolve_payment_handles(
    customer: Customer, settings: MessageSettings
) -> tuple[str, str, list[str]]:
    """Returns (primary_handle_text, all_handles_block, missing_fields)."""
    configured: list[tuple[str, str, str]] = []
    pairs = [
        (PaymentMethod.ZELLE.value, "Zelle", settings.zelle_handle),
        (PaymentMethod.VENMO.value, "Venmo", settings.venmo_handle),
        (PaymentMethod.CASHAPP.value, "Cash App", settings.cashapp_handle),
        (PaymentMethod.PAYPAL.value, "PayPal", settings.paypal_handle),
        (PaymentMethod.APPLE_PAY.value, "Apple Pay", settings.apple_pay_handle),
    ]
    by_method: dict[str, str] = {}
    for key, label, handle in pairs:
        if handle and handle.strip():
            clean = handle.strip()
            configured.append((key, label, clean))
            by_method[key] = f"{label} ({clean})"

    all_block = "\n".join(f"• {label}: {handle}" for _, label, handle in configured)
    missing: list[str] = []

    preferred = customer.payment_method
    if preferred and preferred in by_method:
        primary = by_method[preferred]
    elif preferred in {PaymentMethod.CASH.value, PaymentMethod.OTHER.value}:
        primary = _METHOD_LABELS.get(preferred, "preferred method")
    elif configured:
        primary = " or ".join(f"{label} ({handle})" for _, label, handle in configured)
    else:
        primary = "[set your Zelle/Venmo handle in Message Settings]"
        missing.append("payment_handle")

    return primary, all_block or primary, missing


def render_template_safe(template: str, variables: dict[str, str]) -> str:
    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        return variables.get(key, match.group(0))

    return _PLACEHOLDER_RE.sub(_replace, template)


def build_customer_message_context(
    *,
    customer: Customer,
    message_settings: MessageSettings,
    default_price_cents: int,
    currency: str = "USD",
    stremio_password: str | None = None,
    now: datetime | None = None,
) -> tuple[dict[str, str], list[str]]:
    missing: list[str] = []
    full_name = customer.full_name.strip()
    first_name = full_name.split()[0] if full_name else "there"

    stremio_email = (customer.stremio_email or customer.email or "").strip()
    if not stremio_password:
        missing.append("stremio_password")

    price_cents = effective_price_cents(customer, default_price_cents)
    primary_handle, handles_block, handle_missing = _resolve_payment_handles(
        customer, message_settings
    )
    missing.extend(handle_missing)

    context = {
        "name": full_name,
        "first_name": first_name,
        "email": customer.email,
        "stremio_email": stremio_email,
        "stremio_password": stremio_password or "[not saved yet]",
        "service_name": message_settings.service_name or "Stremio",
        "price": _format_money(price_cents, currency),
        "cycle": customer.billing_cycle,
        "cycle_short": _CYCLE_SHORT.get(customer.billing_cycle, "mo"),
        "next_due_date": _format_date(customer.next_payment_due_at),
        "due_status": _due_status_phrase(customer.next_payment_due_at, now=now),
        "payment_method": _METHOD_LABELS.get(customer.payment_method or "", "Zelle/Venmo"),
        "payment_handle": primary_handle,
        "payment_handles_block": handles_block,
    }
    return context, missing
