from __future__ import annotations

import pytest


async def _login_headers(client) -> dict[str, str]:
    resp = await client.post(
        "/api/auth/login",
        json={"email": "admin@test.local", "password": "super-secret-password"},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_full_vendor_dashboard_lifecycle(api_client) -> None:
    client, fake_torbox = api_client

    # 1. Protected endpoints reject anonymous callers
    unauth = await client.get("/api/dashboard/overview")
    assert unauth.status_code == 401

    headers = await _login_headers(client)

    # 2. Explicit sync populates vendor_snapshot and customers from TorBox
    sync_resp = await client.post("/api/sync", headers=headers)
    assert sync_resp.status_code == 200
    sync_data = sync_resp.json()
    assert sync_data["synced_accounts"] == 2
    assert sync_data["created_customers"] == 2
    assert sync_data["vendor"]["users_allowed"] == 10
    assert sync_data["vendor"]["current_users"] == 2

    # 3. Overview reflects cached DB state (1 expiring soon within 7 days)
    overview_resp = await client.get("/api/dashboard/overview", headers=headers)
    assert overview_resp.status_code == 200
    overview = overview_resp.json()
    assert overview["expiring_soon_count"] == 1
    assert overview["active_customers"] == 2

    # 4. Customer list NEVER leaks raw api_token
    list_resp = await client.get("/api/customers", headers=headers)
    assert list_resp.status_code == 200
    raw_text = list_resp.text
    assert "tb_secret_token_" not in raw_text
    assert "tb_vendor_test_key" not in raw_text

    # 5. One-click provisioning registers in TorBox, fetches & encrypts api_token, returns setup URL
    prov_resp = await client.post(
        "/api/customers/provision",
        headers=headers,
        json={
            "full_name": "Charlie Stream",
            "email": "charlie@example.com",
            "stremio_email": "charlie.stremio@example.com",
            "payment_status": "pending",
        },
    )
    assert prov_resp.status_code == 201
    prov = prov_resp.json()
    assert prov["generated_password"] == "Generated-Pass-123!"
    assert prov["customer"]["has_api_token"] is True
    assert "tb_secret_token_auth_new_3" in prov["addon_setup_url"]
    assert prov["stremio_deep_link"].startswith("stremio://")
    charlie_id = prov["customer"]["id"]

    # 6. Mark paid
    paid_resp = await client.post(f"/api/customers/{charlie_id}/mark-paid", headers=headers)
    assert paid_resp.status_code == 200
    assert paid_resp.json()["payment_status"] == "paid"

    # 7. Protected one-time reveal returns raw api_token & logs TOKEN_FETCHED
    reveal_resp = await client.post(f"/api/customers/{charlie_id}/reveal-token", headers=headers)
    assert reveal_resp.status_code == 200
    assert reveal_resp.json()["api_token"] == "tb_secret_token_auth_new_3"

    # 8. Generate addon URL via custom template
    tpl_resp = await client.post(
        "/api/templates",
        headers=headers,
        json={
            "name": "Custom MediaFusion",
            "description": "Custom template",
            "url_template": "https://mediafusion.example.com/{api_token}/manifest.json",
            "is_default": True,
        },
    )
    assert tpl_resp.status_code == 201
    tpl_id = tpl_resp.json()["id"]

    addon_resp = await client.post(
        f"/api/customers/{charlie_id}/addon-url",
        headers=headers,
        json={"template_id": tpl_id},
    )
    assert addon_resp.status_code == 200
    assert addon_resp.json()["manifest_url"] == "https://mediafusion.example.com/tb_secret_token_auth_new_3/manifest.json"

    # 9. Remove/unlink customer
    rem_resp = await client.post(
        f"/api/customers/{charlie_id}/remove",
        headers=headers,
        json={"unlink_in_torbox": True, "reason": "Subscription ended"},
    )
    assert rem_resp.status_code == 200
    assert rem_resp.json()["unlinked_in_torbox"] is True
    assert rem_resp.json()["customer"]["status"] == "removed"
    assert rem_resp.json()["customer"]["has_api_token"] is False
    assert "auth_new_3" in fake_torbox.removed_ids

    # 10. Audit logs captured all lifecycle events without leaking secrets
    audit_resp = await client.get("/api/audit-logs?page=1&page_size=50", headers=headers)
    assert audit_resp.status_code == 200
    audit_data = audit_resp.json()
    actions = {item["action"] for item in audit_data["items"]}
    assert {
        "SYNC_COMPLETED",
        "USER_REGISTERED",
        "ADDON_URL_GENERATED",
        "TOKEN_FETCHED",
        "USER_REMOVED",
    }.issubset(actions)
    assert "Generated-Pass-123!" not in audit_resp.text
    assert "tb_secret_token_" not in audit_resp.text
