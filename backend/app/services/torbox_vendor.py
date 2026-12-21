from __future__ import annotations

import asyncio
import logging
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.config import Settings
from app.services.rate_limiter import TorBoxRateLimiter

logger = logging.getLogger(__name__)


class TorBoxAPIError(RuntimeError):
    """Raised when the TorBox Vendors API returns an error or cannot be reached."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: str | None = None,
        payload: Any = None,
    ) -> None:
        self.status_code = status_code
        self.error_code = error_code
        self.payload = payload
        super().__init__(message)


@dataclass(slots=True)
class VendorAccountInfo:
    vendor_id: str | None
    vendor_email: str | None
    vendor_status: str
    plan_name: str
    users_allowed: int
    current_users: int
    can_register_new: bool
    can_generate_vouchers: bool
    paid_until: datetime | None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class TorBoxCustomerRecord:
    email: str
    auth_id: str | None
    plan_name: str
    premium_expires_at: datetime | None
    api_token: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class TorBoxRegisterResult:
    email: str
    auth_id: str | None
    password: str | None
    account_existed: bool
    api_token: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


# Standard TorBox plan code mapping (verify against your live TorBox Vendor tier docs)
TORBOX_PLAN_MAP: dict[int, str] = {
    0: "Free",
    1: "Essential",
    2: "Pro",
    3: "Standard",
}


def parse_torbox_datetime(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    if isinstance(value, str):
        cleaned = value.strip()
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(cleaned)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            logger.warning("Unable to parse TorBox timestamp: %r", value)
            return None
    return None


def normalize_plan_name(plan_value: Any) -> str:
    if isinstance(plan_value, int):
        return TORBOX_PLAN_MAP.get(plan_value, f"Plan {plan_value}")
    if isinstance(plan_value, str) and plan_value.strip():
        if plan_value.strip().isdigit():
            code = int(plan_value.strip())
            return TORBOX_PLAN_MAP.get(code, f"Plan {code}")
        return plan_value.strip()
    return "Vendor Pool"


class TorBoxVendorClient:
    """
    Async client for the official TorBox Vendors API (https://api.torbox.app/v1/api/vendors/*).

    Features:
      - Bearer token authentication via TORBOX_VENDOR_API_KEY
      - In-process async rate limiting (1.1s spacing + 15/hr write cap)
      - Exponential backoff retries on 429 (respects Retry-After) and transient 5xx/network errors
      - Configurable remove/unlink endpoint for vendor tier differences
    """

    def __init__(
        self,
        settings: Settings,
        rate_limiter: TorBoxRateLimiter,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings
        self.rate_limiter = rate_limiter
        self._external_client = http_client is not None
        self._client = http_client or httpx.AsyncClient(
            base_url=settings.torbox_api_base_url.rstrip("/"),
            timeout=httpx.Timeout(settings.torbox_request_timeout_seconds),
            headers={"Accept": "application/json"},
        )
        # In-memory store used ONLY when TORBOX_MOCK_MODE=true for local offline UI testing
        self._mock_users: dict[str, dict[str, Any]] = {}

    async def aclose(self) -> None:
        if not self._external_client:
            await self._client.aclose()

    def _auth_headers(self) -> dict[str, str]:
        api_key = self.settings.torbox_vendor_api_key.strip()
        if not api_key:
            raise TorBoxAPIError(
                "TORBOX_VENDOR_API_KEY is not configured. Add it to your .env file.",
                status_code=500,
                error_code="MISSING_VENDOR_API_KEY",
            )
        return {"Authorization": f"Bearer {api_key}"}

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        is_write: bool = False,
    ) -> Any:
        headers = self._auth_headers()
        max_attempts = max(1, self.settings.torbox_max_retries)
        last_error: Exception | None = None

        for attempt in range(1, max_attempts + 1):
            # Only consume the hourly write quota on the first attempt; retries still obey 1.1s spacing
            await self.rate_limiter.acquire(is_write=(is_write and attempt == 1))
            try:
                response = await self._client.request(
                    method=method,
                    url=path,
                    params=params,
                    json=json_body,
                    headers=headers,
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt < max_attempts:
                    backoff = min(2.0 ** attempt, 10.0)
                    logger.warning(
                        "TorBox network error on %s %s (attempt %d/%d): %s; retrying in %.1fs",
                        method,
                        path,
                        attempt,
                        max_attempts,
                        exc,
                        backoff,
                    )
                    await asyncio.sleep(backoff)
                    continue
                raise TorBoxAPIError(
                    f"TorBox API unreachable after {max_attempts} attempts: {exc}",
                    status_code=502,
                    error_code="NETWORK_ERROR",
                ) from exc

            # Retry on HTTP 429 or transient 5xx responses
            if response.status_code == 429 or 500 <= response.status_code < 600:
                retry_after_header = response.headers.get("Retry-After")
                try:
                    retry_after = (
                        float(retry_after_header)
                        if retry_after_header is not None
                        else min(2.0 ** attempt, 12.0)
                    )
                except ValueError:
                    retry_after = min(2.0 ** attempt, 12.0)

                if attempt < max_attempts:
                    logger.warning(
                        "TorBox returned HTTP %d on %s %s (attempt %d/%d); retrying in %.1fs",
                        response.status_code,
                        method,
                        path,
                        attempt,
                        max_attempts,
                        retry_after,
                    )
                    await asyncio.sleep(max(retry_after, self.settings.torbox_min_request_interval_seconds))
                    continue

            try:
                payload = response.json()
            except ValueError as exc:
                raise TorBoxAPIError(
                    f"TorBox returned non-JSON response (HTTP {response.status_code}).",
                    status_code=response.status_code,
                    error_code="INVALID_JSON",
                ) from exc

            if response.status_code >= 400 or (isinstance(payload, dict) and payload.get("success") is False):
                detail = (
                    payload.get("detail")
                    or payload.get("message")
                    or payload.get("error")
                    or f"TorBox API error (HTTP {response.status_code})"
                    if isinstance(payload, dict)
                    else f"TorBox API error (HTTP {response.status_code})"
                )
                error_code = payload.get("error") if isinstance(payload, dict) else None
                raise TorBoxAPIError(
                    str(detail),
                    status_code=response.status_code,
                    error_code=str(error_code) if error_code else None,
                    payload=payload,
                )

            if isinstance(payload, dict) and "data" in payload:
                return payload["data"]
            return payload

        raise TorBoxAPIError(
            f"TorBox API request failed: {last_error}",
            status_code=502,
            error_code="REQUEST_FAILED",
        )

    # -------------------------------------------------------------------------
    # 1. GET /v1/api/vendors/account
    # -------------------------------------------------------------------------
    async def get_vendor_account(self) -> VendorAccountInfo:
        if self.settings.torbox_mock_mode:
            return self._mock_vendor_account()

        data = await self._request("GET", "/v1/api/vendors/account")
        if not isinstance(data, dict):
            raise TorBoxAPIError("Unexpected payload from /v1/api/vendors/account", payload=data)

        # NOTE: TorBox vendor_account response fields documented as:
        # vendor_id, vendor_email, vendor_status ('pending'|'active'), users_allowed,
        # current_users, plan, paid_until, can_register_new, can_generate_vouchers.
        # Fallback keys below guard against minor vendor API naming variations.
        status_val = str(
            data.get("vendor_status") or data.get("status") or "pending"
        ).strip().lower()
        raw_plan = data.get("plan") if data.get("plan") is not None else data.get("plan_name")
        plan_val = normalize_plan_name(raw_plan)
        paid_until = parse_torbox_datetime(data.get("paid_until"))

        return VendorAccountInfo(
            vendor_id=str(data.get("vendor_id") or data.get("id") or "") or None,
            vendor_email=data.get("vendor_email") or data.get("email"),
            vendor_status=status_val,
            plan_name=plan_val,
            users_allowed=int(data.get("users_allowed") or 0),
            current_users=int(data.get("current_users") or 0),
            can_register_new=bool(data.get("can_register_new", False)),
            can_generate_vouchers=bool(data.get("can_generate_vouchers", False)),
            paid_until=paid_until,
            raw={k: v for k, v in data.items() if k != "vendor_token"},
        )

    # -------------------------------------------------------------------------
    # 2. GET /v1/api/vendors/getaccounts
    # -------------------------------------------------------------------------
    async def get_vendor_accounts(self) -> list[TorBoxCustomerRecord]:
        if self.settings.torbox_mock_mode:
            return [self._to_customer_record(u) for u in self._mock_users.values()]

        data = await self._request("GET", "/v1/api/vendors/getaccounts")
        if data is None:
            return []
        if isinstance(data, dict):
            # Guard in case a vendor tier wraps accounts under {"accounts": [...]} or {"users": [...]}
            items = data.get("accounts") or data.get("users") or []
        elif isinstance(data, list):
            items = data
        else:
            raise TorBoxAPIError("Unexpected payload from /v1/api/vendors/getaccounts", payload=data)

        return [self._to_customer_record(item) for item in items if isinstance(item, dict)]

    # -------------------------------------------------------------------------
    # 3. GET /v1/api/vendors/getaccount?user_auth_id={auth_id}
    # -------------------------------------------------------------------------
    async def get_vendor_account_by_id(self, auth_id: str) -> TorBoxCustomerRecord:
        if self.settings.torbox_mock_mode:
            user = self._mock_users.get(auth_id)
            if not user:
                raise TorBoxAPIError(f"Mock user {auth_id} not found", status_code=404)
            return self._to_customer_record(user)

        data = await self._request(
            "GET",
            "/v1/api/vendors/getaccount",
            params={"user_auth_id": auth_id},
        )
        if not isinstance(data, dict):
            raise TorBoxAPIError("Unexpected payload from /v1/api/vendors/getaccount", payload=data)
        return self._to_customer_record(data)

    # -------------------------------------------------------------------------
    # 4. POST /v1/api/vendors/registeruser
    # -------------------------------------------------------------------------
    async def register_vendor_user(
        self,
        email: str,
        *,
        # NOTE: Optional TorBox payload fields — verify against your live vendor tier docs.
        # Most vendor tiers inherit plan & paid_until automatically from the vendor account
        # and only require {"email": "..."}. Pass optional fields only if your tier supports them.
        extra_payload: dict[str, Any] | None = None,
    ) -> TorBoxRegisterResult:
        normalized_email = email.strip().lower()
        if self.settings.torbox_mock_mode:
            return self._mock_register_user(normalized_email)

        body: dict[str, Any] = {
            "email": normalized_email,
            # OPTIONAL VENDOR-TIER FIELDS (uncomment or pass via extra_payload if supported by your tier):
            # "plan": 1,               # Optional plan override if your vendor tier allows per-user plans
            # "days": 30,              # Optional duration override if your vendor tier uses day credits
            # "send_email": True,      # Optional welcome email toggle
        }
        if extra_payload:
            body.update(extra_payload)

        data = await self._request(
            "POST",
            "/v1/api/vendors/registeruser",
            json_body=body,
            is_write=True,
        )
        if not isinstance(data, dict):
            raise TorBoxAPIError("Unexpected payload from /v1/api/vendors/registeruser", payload=data)

        raw_password = data.get("password")
        account_existed = str(raw_password or "").strip().upper() == "ALREADY_SET"
        generated_password = None if (not raw_password or account_existed) else str(raw_password)

        auth_id = data.get("auth_id") or data.get("user_auth_id") or data.get("id")
        api_token = data.get("api_token") or data.get("token")

        return TorBoxRegisterResult(
            email=str(data.get("email") or normalized_email).strip().lower(),
            auth_id=str(auth_id) if auth_id is not None else None,
            password=generated_password,
            account_existed=account_existed,
            api_token=str(api_token) if api_token else None,
            raw={k: v for k, v in data.items() if k not in {"password", "api_token", "token"}},
        )

    # -------------------------------------------------------------------------
    # 5. Remove / Unlink Vendor User (configurable path & method)
    # -------------------------------------------------------------------------
    async def remove_vendor_user(self, auth_id: str) -> dict[str, Any]:
        """
        Unlink or remove a customer from the vendor pool by auth_id.

        The exact endpoint path, HTTP method, and identifier key can vary by TorBox vendor tier,
        so all three are configurable via env vars:
          - TORBOX_REMOVE_USER_PATH (default: /v1/api/vendors/removeaccount)
          - TORBOX_REMOVE_USER_METHOD (default: POST; supports POST or DELETE)
          - TORBOX_REMOVE_USER_ID_FIELD (default: user_auth_id)
        """
        if self.settings.torbox_mock_mode:
            self._mock_users.pop(auth_id, None)
            return {"removed": True, "auth_id": auth_id, "mock": True}

        path = self.settings.torbox_remove_user_path.strip()
        method = self.settings.torbox_remove_user_method.upper()
        id_field = self.settings.torbox_remove_user_id_field.strip() or "user_auth_id"

        # Support path templates like /v1/api/vendors/removeaccount/{auth_id} if configured
        if "{auth_id}" in path:
            resolved_path = path.format(auth_id=auth_id)
            params = None
            body = None
        elif method == "DELETE":
            resolved_path = path
            params = {id_field: auth_id}
            body = None
        else:
            resolved_path = path
            params = None
            body = {id_field: auth_id}

        data = await self._request(
            method,
            resolved_path,
            params=params,
            json_body=body,
            is_write=True,
        )
        return data if isinstance(data, dict) else {"result": data}

    # -------------------------------------------------------------------------
    # Helpers & Opt-in Mock Mode
    # -------------------------------------------------------------------------
    @staticmethod
    def _to_customer_record(item: dict[str, Any]) -> TorBoxCustomerRecord:
        auth_id = item.get("auth_id") or item.get("user_auth_id") or item.get("id")
        # NOTE: TorBox getaccount returns `api_token` (or `token` in some payloads)
        api_token = item.get("api_token") or item.get("token")
        raw_plan = item.get("plan") if item.get("plan") is not None else item.get("plan_name")
        return TorBoxCustomerRecord(
            email=str(item.get("email") or "").strip().lower(),
            auth_id=str(auth_id) if auth_id is not None else None,
            plan_name=normalize_plan_name(raw_plan),
            premium_expires_at=parse_torbox_datetime(item.get("premium_expires_at")),
            api_token=str(api_token) if api_token else None,
            raw={k: v for k, v in item.items() if k not in {"api_token", "token", "password"}},
        )

    def _mock_vendor_account(self) -> VendorAccountInfo:
        return VendorAccountInfo(
            vendor_id="mock-vendor-001",
            vendor_email=self.settings.admin_email,
            vendor_status="active",
            plan_name="Pro",
            users_allowed=25,
            current_users=len(self._mock_users),
            can_register_new=len(self._mock_users) < 25,
            can_generate_vouchers=True,
            paid_until=datetime.now(timezone.utc) + timedelta(days=45),
            raw={"mock_mode": True},
        )

    def _mock_register_user(self, email: str) -> TorBoxRegisterResult:
        auth_id = f"tb_mock_{uuid.uuid4().hex[:12]}"
        api_token = f"tb_tok_{secrets.token_hex(16)}"
        password = f"TB-{secrets.token_urlsafe(10)}"
        expires = datetime.now(timezone.utc) + timedelta(days=45)
        self._mock_users[auth_id] = {
            "email": email,
            "auth_id": auth_id,
            "plan": 2,
            "premium_expires_at": expires.isoformat(),
            "api_token": api_token,
        }
        return TorBoxRegisterResult(
            email=email,
            auth_id=auth_id,
            password=password,
            account_existed=False,
            api_token=api_token,
            raw={"mock_mode": True},
        )
