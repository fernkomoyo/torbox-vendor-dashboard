from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.services.billing import (
    add_calendar_months,
    advance_due_date,
    calculate_torbox_invoice,
    torbox_volume_discount_info,
)


async def _login_headers(client) -> dict[str, str]:
    resp = await client.post(
        "/api/auth/login",
        json={"email": "admin@test.local", "password": "super-secret-password"},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_torbox_partner_volume_discount_tiers() -> None:
    # 0-10 accounts: 0% discount
    assert torbox_volume_discount_info(0) == (0, 11, 10)
    assert torbox_volume_discount_info(10) == (0, 1, 10)
    inv_10 = calculate_torbox_invoice(10, 300)
    assert inv_10.discount_percent == 0
    assert inv_10.estimated_invoice_cents == 3000

    # Official TorBox doc example: 20 users on Essential ($3/mo) -> 10% off -> $54.00
    inv_20 = calculate_torbox_invoice(20, 300)
    assert inv_20.discount_percent == 10
    assert inv_20.gross_cost_cents == 6000
    assert inv_20.discount_cents == 600
    assert inv_20.estimated_invoice_cents == 5400
    assert inv_20.effective_seat_cost_cents == 270
    assert inv_20.next_tier_seats_needed == 31
    assert inv_20.next_tier_discount_percent == 20

    # 51-100 accounts: 20% discount
    inv_60 = calculate_torbox_invoice(60, 300)
    assert inv_60.discount_percent == 20
    assert inv_60.estimated_invoice_cents == 14400
    assert inv_60.next_tier_seats_needed == 41
    assert inv_60.next_tier_discount_percent == 30

    # 101+ accounts: 30% discount (top tier)
    inv_120 = calculate_torbox_invoice(120, 300)
    assert inv_120.discount_percent == 30
    assert inv_120.estimated_invoice_cents == 25200
    assert inv_120.next_tier_seats_needed is None
    assert inv_120.next_tier_discount_percent is None


def test_calendar_month_advancement() -> None:
    jan31 = datetime(2026, 1, 31, 15, 0, tzinfo=timezone.utc)
    feb28 = add_calendar_months(jan31, 1)
    assert feb28 == datetime(2026, 2, 28, 15, 0, tzinfo=timezone.utc)

    # Paying early extends from existing future due date
    paid_early = datetime(2026, 1, 20, 10, 0, tzinfo=timezone.utc)
    extended = advance_due_date(jan31, 1, paid_at=paid_early)
    assert extended == datetime(2026, 2, 28, 15, 0, tzinfo=timezone.utc)

    # Paying overdue starts fresh from paid_at
    paid_late = datetime(2026, 3, 5, 12, 0, tzinfo=timezone.utc)
    restarted = advance_due_date(jan31, 3, paid_at=paid_late)
    assert restarted == datetime(2026, 6, 5, 12, 0, tzinfo=timezone.utc)


@pytest.mark.asyncio
async def test_phase1_billing_ledger_auto_overdue_and_profit(api_client) -> None:
    client, _fake_torbox = api_client
    headers = await _login_headers(client)

    # 1. Sync initial 2 TorBox accounts (Pro plan)
    sync_resp = await client.post("/api/sync", headers=headers)
    assert sync_resp.status_code == 200

    # 2. Configure billing settings: Essential ($3/seat) & default customer price $6/mo
    settings_resp = await client.patch(
        "/api/billing/settings",
        headers=headers,
        json={
            "torbox_plan_tier": "essential",
            "default_customer_price_cents": 600,
            "snapshot_lead_days": 7,
            "grace_period_days": 0,
        },
    )
    assert settings_resp.status_code == 200
    settings_data = settings_resp.json()
    assert settings_data["torbox_plan_tier"] == "essential"
    assert settings_data["torbox_seat_msrp_cents"] == 300
    assert settings_data["default_customer_price_cents"] == 600

    # 3. Provision a quarterly customer who pays upfront ($15/quarter = $5/mo MRR)
    prov_resp = await client.post(
        "/api/customers/provision",
        headers=headers,
        json={
            "full_name": "Elena Quarterly",
            "email": "elena@example.com",
            "payment_status": "paid",
            "billing_cycle": "quarterly",
            "price_cents": 1500,
            "payment_method": "zelle",
            "record_initial_payment": True,
        },
    )
    assert prov_resp.status_code == 201
    elena = prov_resp.json()["customer"]
    elena_id = elena["id"]
    assert elena["billing_cycle"] == "quarterly"
    assert elena["price_cents"] == 1500
    assert elena["payment_method"] == "zelle"
    assert elena["next_payment_due_at"] is not None

    # Initial payment was automatically recorded in the ledger
    ledger_resp = await client.get(f"/api/customers/{elena_id}/payments", headers=headers)
    assert ledger_resp.status_code == 200
    ledger = ledger_resp.json()
    assert ledger["total_count"] == 1
    assert ledger["total_paid_cents"] == 1500
    assert ledger["items"][0]["period_months"] == 3

    # 4. Simulate an overdue customer by setting next_payment_due_at in the past
    list_resp = await client.get("/api/customers", headers=headers)
    customers = list_resp.json()["items"]
    alice = next(c for c in customers if c["email"] == "alice@example.com")
    bob = next(c for c in customers if c["email"] == "bob@example.com")

    past_due = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    patch_alice = await client.patch(
        f"/api/customers/{alice['id']}",
        headers=headers,
        json={
            "payment_status": "paid",
            "billing_cycle": "monthly",
            "price_cents": 500,
            "payment_method": "venmo",
            "next_payment_due_at": past_due,
        },
    )
    assert patch_alice.status_code == 200
    # Auto-overdue immediately flags Alice as overdue despite stored "paid"
    assert patch_alice.json()["payment_status"] == "overdue"

    # Make Bob comped
    patch_bob = await client.patch(
        f"/api/customers/{bob['id']}",
        headers=headers,
        json={"billing_cycle": "comped"},
    )
    assert patch_bob.status_code == 200
    assert patch_bob.json()["payment_status"] == "comped"
    assert patch_bob.json()["effective_price_cents"] == 0

    # Filtering by payment_status=overdue finds auto-overdue Alice
    overdue_list = await client.get("/api/customers?payment_status=overdue", headers=headers)
    assert overdue_list.status_code == 200
    assert [c["email"] for c in overdue_list.json()["items"]] == ["alice@example.com"]

    # 5. Dashboard overview reflects MRR, collected, overdue, TorBox invoice & net profit
    # Active customers: Alice ($5/mo, overdue), Bob (comped $0), Elena ($15/3mo = $5/mo MRR)
    # Total MRR = $10.00 (1000 cents). Collected this month = $15.00 (1500 cents).
    # Billable TorBox seats = 3 * $3.00 (0% tier) = $9.00 (900 cents).
    # Net profit (MRR) = +$1.00 (100 cents). Potential savings if pruning 1 overdue = $3.00 (300 cents).
    overview_resp = await client.get("/api/dashboard/overview", headers=headers)
    assert overview_resp.status_code == 200
    billing = overview_resp.json()["billing"]
    assert billing["mrr_cents"] == 1000
    assert billing["collected_this_month_cents"] == 1500
    assert billing["overdue_count"] == 1
    assert billing["unpaid_overdue_cents"] == 500
    assert billing["paying_customers_count"] == 2
    assert billing["comped_customers_count"] == 1
    assert billing["torbox_invoice"]["billable_seats"] == 3
    assert billing["torbox_invoice"]["discount_percent"] == 0
    assert billing["torbox_invoice"]["estimated_invoice_cents"] == 900
    assert billing["net_profit_mrr_cents"] == 100
    assert billing["potential_snapshot_savings_cents"] == 300
    assert billing["next_snapshot_at"] is not None

    # 6. Record payment for overdue Alice -> marks paid, logs payment, advances due date into future
    rec_resp = await client.post(
        f"/api/customers/{alice['id']}/payments",
        headers=headers,
        json={"notes": "Venmo received"},
    )
    assert rec_resp.status_code == 201
    rec_data = rec_resp.json()
    assert rec_data["payment"]["amount_cents"] == 500
    assert rec_data["payment"]["payment_method"] == "venmo"
    assert rec_data["customer"]["payment_status"] == "paid"
    new_due = datetime.fromisoformat(rec_data["customer"]["next_payment_due_at"])
    assert new_due > datetime.now(timezone.utc) + timedelta(days=25)

    # 7. Delete a mistaken payment entry
    payment_id = rec_data["payment"]["id"]
    del_resp = await client.delete(
        f"/api/customers/{alice['id']}/payments/{payment_id}",
        headers=headers,
    )
    assert del_resp.status_code == 204
    alice_ledger = await client.get(f"/api/customers/{alice['id']}/payments", headers=headers)
    assert alice_ledger.json()["total_count"] == 0

    # 8. Audit logs captured PAYMENT_RECORDED, PAYMENT_DELETED, BILLING_SETTINGS_UPDATED
    audit_resp = await client.get("/api/audit-logs?page=1&page_size=50", headers=headers)
    actions = {item["action"] for item in audit_resp.json()["items"]}
    assert {
        "PAYMENT_RECORDED",
        "PAYMENT_DELETED",
        "BILLING_SETTINGS_UPDATED",
    }.issubset(actions)
