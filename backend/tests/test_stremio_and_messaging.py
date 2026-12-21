from __future__ import annotations

import pytest

from app.services.stremio import generate_tv_friendly_password, merge_addon_collection


async def _login_headers(client) -> dict[str, str]:
    resp = await client.post(
        "/api/auth/login",
        json={"email": "admin@test.local", "password": "super-secret-password"},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_tv_friendly_password_and_addon_merge() -> None:
    pw = generate_tv_friendly_password()
    assert len(pw) == 14  # e.g. K7m4-P9x2-W5n8
    assert pw.count("-") == 2
    for ambiguous in ("0", "O", "1", "l", "I"):
        assert ambiguous not in pw

    existing = [
        {
            "transportUrl": "https://v3-cinemeta.strem.io/manifest.json",
            "manifest": {"id": "com.linvo.cinemeta", "name": "Cinemeta"},
        },
        {
            "transportUrl": "https://watchhub.strem.io/manifest.json",
            "manifest": {"id": "org.stremio.watchhub", "name": "WatchHub"},
        },
        {
            "transportUrl": "https://channels.strem.io/manifest.json",
            "manifest": {"id": "com.linvo.stremiochannels", "name": "YouTube"},
        },
        {
            "transportUrl": "https://pubdomain.strem.io/manifest.json",
            "manifest": {"id": "org.stremio.pubdomainmovies", "name": "Public Domain Movies"},
        },
        {
            "transportUrl": "https://opensubtitles-v3.strem.io/manifest.json",
            "manifest": {"id": "org.stremio.opensubtitlesv3", "name": "OpenSubtitles v3"},
        },
        {
            "transportUrl": "https://torrentio.strem.fun/old_key/manifest.json",
            "manifest": {"id": "com.stremio.torrentio.addon", "name": "Torrentio"},
        },
    ]
    merged = merge_addon_collection(
        existing,
        [
            (
                "https://torrentio.strem.fun/new_key/manifest.json",
                {"id": "com.stremio.torrentio.addon", "name": "Torrentio"},
            ),
            (
                "https://aio.example.com/u/123/manifest.json",
                {"id": "aiostreams.v2", "name": "AIOStreams"},
            ),
        ],
        remove_watchhub=True,
    )
    ids = [item["manifest"]["id"] for item in merged]
    assert ids == [
        "com.linvo.cinemeta",
        "org.stremio.opensubtitlesv3",
        "com.stremio.torrentio.addon",
        "aiostreams.v2",
    ]
    torrentio = next(item for item in merged if item["manifest"]["id"] == "com.stremio.torrentio.addon")
    assert torrentio["transportUrl"] == "https://torrentio.strem.fun/new_key/manifest.json"

    # Verify AIOMetadata placement at top + built-in Cinebye Cinemeta catalog patch
    cinemeta_with_cats = [
        {
            "transportUrl": "https://v3-cinemeta.strem.io/manifest.json",
            "manifest": {
                "id": "com.linvo.cinemeta",
                "name": "Cinemeta",
                "resources": ["catalog", "meta"],
                "catalogs": [{"id": "top", "type": "movie"}],
            },
        }
    ]
    merged_patched = merge_addon_collection(
        cinemeta_with_cats,
        [
            (
                "https://aiometadata.elfhosted.com/stremio/test/manifest.json",
                {
                    "id": "aio-metadata",
                    "name": "AIOMetadata | ElfHosted",
                    "resources": ["catalog", "meta", "subtitles"],
                },
            ),
            (
                "https://torrentio.strem.fun/new_key/manifest.json",
                {
                    "id": "com.stremio.torrentio.addon",
                    "name": "Torrentio",
                    "resources": ["stream"],
                },
            ),
        ],
        remove_watchhub=True,
        patch_cinemeta=True,
    )
    assert [item["manifest"]["id"] for item in merged_patched] == [
        "aio-metadata",
        "com.linvo.cinemeta",
        "com.stremio.torrentio.addon",
    ]
    patched_cinemeta = merged_patched[1]["manifest"]
    assert patched_cinemeta["catalogs"] == []
    assert "catalog" not in patched_cinemeta["resources"]
    assert "meta" in patched_cinemeta["resources"]


@pytest.mark.asyncio
async def test_phase2_managed_stremio_vault_sync_and_messages(api_client) -> None:
    client, _fake_torbox = api_client
    headers = await _login_headers(client)

    # 1. Configure message templates & Zelle/Venmo handles
    msg_cfg_resp = await client.patch(
        "/api/messaging/settings",
        headers=headers,
        json={
            "service_name": "CasaStream",
            "zelle_handle": "pay@casastream.app",
            "venmo_handle": "@casastream",
        },
    )
    assert msg_cfg_resp.status_code == 200
    assert msg_cfg_resp.json()["zelle_handle"] == "pay@casastream.app"

    # 2. Provision a customer (without Stremio password yet)
    prov_resp = await client.post(
        "/api/customers/provision",
        headers=headers,
        json={
            "full_name": "Marco Rossi",
            "email": "marco@example.com",
            "stremio_email": "marco.tv@example.com",
            "payment_status": "paid",
            "billing_cycle": "monthly",
            "price_cents": 500,
            "payment_method": "zelle",
        },
    )
    assert prov_resp.status_code == 201
    marco_id = prov_resp.json()["customer"]["id"]
    assert prov_resp.json()["customer"]["has_stremio_password"] is False

    # 3. Get available addon templates (default Torrentio + TorBox Official)
    tpls_resp = await client.get("/api/templates", headers=headers)
    assert tpls_resp.status_code == 200
    template_ids = [t["id"] for t in tpls_resp.json()]
    assert len(template_ids) >= 2

    # 4. Auto-register Stremio account & push addons straight to Stremio cloud
    sync_resp = await client.post(
        f"/api/customers/{marco_id}/stremio/sync-addons",
        headers=headers,
        json={
            "template_ids": template_ids,
            "auto_register_if_missing": True,
            "remove_watchhub": True,
        },
    )
    assert sync_resp.status_code == 200
    sync_data = sync_resp.json()
    assert sync_data["account_registered"] is True
    assert sync_data["stremio_email"] == "marco.tv@example.com"
    generated_pw = sync_data["generated_stremio_password"]
    assert generated_pw and len(generated_pw) == 14
    assert sync_data["synced_addons"] == ["Torrentio", "TorBox Official"]
    # Cinemeta + 2 synced addons (WatchHub stripped!)
    assert sync_data["total_addons_on_account"] == 3
    assert sync_data["customer"]["has_stremio_password"] is True
    assert sync_data["customer"]["stremio_synced_addons"] == ["Torrentio", "TorBox Official"]

    # 5. Customer list & audit logs NEVER leak the Stremio password
    list_resp = await client.get("/api/customers", headers=headers)
    assert generated_pw not in list_resp.text

    # 6. Protected one-time reveal returns Stremio password
    reveal_resp = await client.post(
        f"/api/customers/{marco_id}/stremio/reveal-password",
        headers=headers,
    )
    assert reveal_resp.status_code == 200
    assert reveal_resp.json()["stremio_password"] == generated_pw

    # 7. 1-click Welcome Message includes Stremio email + decrypted password (no manifest URLs!)
    welcome_resp = await client.post(
        f"/api/customers/{marco_id}/messages/welcome",
        headers=headers,
    )
    assert welcome_resp.status_code == 200
    welcome_data = welcome_resp.json()
    assert welcome_data["has_stremio_password"] is True
    assert "Hey Marco!" in welcome_data["message"]
    assert "CasaStream" in welcome_data["message"]
    assert "marco.tv@example.com" in welcome_data["message"]
    assert generated_pw in welcome_data["message"]
    assert "manifest.json" not in welcome_data["message"]

    # 8. 1-click Renewal Reminder uses saved Zelle handle and $5/mo price
    renewal_resp = await client.post(
        f"/api/customers/{marco_id}/messages/renewal",
        headers=headers,
    )
    assert renewal_resp.status_code == 200
    renewal_msg = renewal_resp.json()["message"]
    assert "Hey Marco!" in renewal_msg
    assert "$5" in renewal_msg
    assert "Zelle (pay@casastream.app)" in renewal_msg
    assert generated_pw not in renewal_msg

    # 9. Audit trail recorded all Phase 2 events without leaking passwords
    audit_resp = await client.get("/api/audit-logs?page=1&page_size=50", headers=headers)
    actions = {item["action"] for item in audit_resp.json()["items"]}
    assert {
        "MESSAGE_SETTINGS_UPDATED",
        "STREMIO_ACCOUNT_REGISTERED",
        "STREMIO_ADDONS_SYNCED",
        "STREMIO_PASSWORD_REVEALED",
    }.issubset(actions)
    assert generated_pw not in audit_resp.text
