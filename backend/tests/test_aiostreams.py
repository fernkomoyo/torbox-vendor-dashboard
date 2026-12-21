from __future__ import annotations

import httpx
import pytest
import respx

from app.services.aiostreams import (
    AIOStreamsClient,
    inject_torbox_api_key,
    normalize_instance_url,
)


def test_normalize_instance_url_and_key_injection() -> None:
    assert (
        normalize_instance_url("https://aiostreamsfortheweebs.midnightignite.me/stremio/configure/")
        == "https://aiostreamsfortheweebs.midnightignite.me"
    )
    assert (
        normalize_instance_url("https://aiostreamsfortheweebs.midnightignite.me/stremio")
        == "https://aiostreamsfortheweebs.midnightignite.me"
    )

    sample = {
        "addonName": "AIOStreams",
        "services": [
            {"id": "torbox", "enabled": True, "credentials": {}},
            {"id": "realdebrid", "enabled": False, "credentials": {}},
        ],
    }
    injected = inject_torbox_api_key(sample, "tb_live_key_123")
    # Original must remain untouched (deep copy)
    assert sample["services"][0]["credentials"] == {}
    assert injected["services"][0]["credentials"]["apiKey"] == "tb_live_key_123"


@pytest.mark.asyncio
@respx.mock
async def test_aiostreams_create_update_delete_flow() -> None:
    base = "https://aiostreamsfortheweebs.midnightignite.me"

    create_route = respx.post(f"{base}/api/v1/user").mock(
        return_value=httpx.Response(
            201,
            json={
                "success": True,
                "detail": "User was successfully created",
                "error": None,
                "data": {
                    "uuid": "11111111-2222-3333-4444-555555555555",
                    "encryptedPassword": "enc_pw_abc",
                },
            },
        )
    )
    update_route = respx.put(f"{base}/api/v1/user").mock(
        return_value=httpx.Response(
            200,
            json={"success": True, "detail": "User updated successfully", "data": {}},
        )
    )
    delete_route = respx.delete(f"{base}/api/v1/user").mock(
        return_value=httpx.Response(
            200,
            json={"success": True, "detail": "User deleted successfully", "data": None},
        )
    )

    client = AIOStreamsClient()
    try:
        profile = await client.create_user(
            f"{base}/stremio",
            config_json={"services": [{"id": "torbox", "enabled": True, "credentials": {}}]},
            torbox_api_token="tb_user_key_xyz",
            password="test-password-123",
        )
        assert profile.uuid == "11111111-2222-3333-4444-555555555555"
        assert (
            profile.manifest_url
            == f"{base}/stremio/11111111-2222-3333-4444-555555555555/enc_pw_abc/manifest.json"
        )
        assert profile.stremio_deep_link.startswith("stremio://")
        assert create_route.call_count == 1

        await client.update_user(
            base,
            uuid=profile.uuid,
            password=profile.password,
            config_json={"services": [{"id": "torbox", "enabled": True, "credentials": {}}]},
            torbox_api_token="tb_user_key_xyz",
        )
        assert update_route.call_count == 1
        assert update_route.calls[0].request.headers["authorization"].startswith("Basic ")

        await client.delete_user(base, uuid=profile.uuid, password=profile.password)
        assert delete_route.call_count == 1
    finally:
        await client.aclose()
