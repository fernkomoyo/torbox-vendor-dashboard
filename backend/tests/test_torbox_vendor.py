from __future__ import annotations

import httpx
import pytest
import respx

from app.config import Settings
from app.services.rate_limiter import TorBoxRateLimiter
from app.services.torbox_vendor import TorBoxVendorClient


@pytest.mark.asyncio
@respx.mock
async def test_torbox_client_endpoints_and_429_retry() -> None:
    settings = Settings(
        _env_file=None,
        torbox_api_base_url="https://api.torbox.app",
        torbox_vendor_api_key="vendor_live_key_xyz",
        torbox_mock_mode=False,
        torbox_min_request_interval_seconds=0.0,
        torbox_max_retries=3,
        torbox_remove_user_path="/v1/api/vendors/removeaccount",
        torbox_remove_user_method="POST",
    )
    limiter = TorBoxRateLimiter(min_interval_seconds=0.0, write_limit_per_hour=15)

    # First call hits 429, second succeeds
    account_route = respx.get("https://api.torbox.app/v1/api/vendors/account").mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "0"}, json={"success": False, "detail": "Rate limited"}),
            httpx.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "vendor_id": "v_123",
                        "vendor_email": "owner@example.com",
                        "vendor_status": "active",
                        "plan": 2,
                        "users_allowed": 50,
                        "current_users": 4,
                        "can_register_new": True,
                        "can_generate_vouchers": False,
                        "paid_until": "2027-02-01T00:00:00Z",
                    },
                },
            ),
        ]
    )

    register_route = respx.post("https://api.torbox.app/v1/api/vendors/registeruser").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "email": "friend@example.com",
                    "auth_id": "auth_99",
                    "password": "ALREADY_SET",
                },
            },
        )
    )

    remove_route = respx.post("https://api.torbox.app/v1/api/vendors/removeaccount").mock(
        return_value=httpx.Response(200, json={"success": True, "data": {"removed": True}})
    )

    client = TorBoxVendorClient(settings=settings, rate_limiter=limiter)
    try:
        vendor = await client.get_vendor_account()
        assert vendor.vendor_status == "active"
        assert vendor.plan_name == "Pro"
        assert vendor.users_allowed == 50
        assert account_route.call_count == 2
        assert account_route.calls[0].request.headers["authorization"] == "Bearer vendor_live_key_xyz"

        reg = await client.register_vendor_user("Friend@Example.com")
        assert reg.email == "friend@example.com"
        assert reg.account_existed is True
        assert reg.password is None
        assert register_route.call_count == 1

        await client.remove_vendor_user("auth_99")
        assert remove_route.call_count == 1
    finally:
        await client.aclose()
