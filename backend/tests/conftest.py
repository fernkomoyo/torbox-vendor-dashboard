from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import Settings, get_settings
from app.database import Base, get_db
from app.main import create_app
from app.services.aiostreams import AIOStreamsClient
from app.services.rate_limiter import TorBoxRateLimiter
from app.services.stremio import StremioAPIError, StremioAuthResult, StremioClient
from app.services.sync_service import ensure_default_templates
from app.services.torbox_vendor import (
    TorBoxCustomerRecord,
    TorBoxRegisterResult,
    TorBoxVendorClient,
    VendorAccountInfo,
)


class FakeTorBoxVendorClient(TorBoxVendorClient):
    """Deterministic fake TorBox client for API integration tests."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(
            settings=settings,
            rate_limiter=TorBoxRateLimiter(min_interval_seconds=0.0, write_limit_per_hour=15),
        )
        self.accounts: dict[str, dict] = {
            "auth_existing_1": {
                "email": "alice@example.com",
                "auth_id": "auth_existing_1",
                "plan_name": "Pro",
                "premium_expires_at": datetime.now(timezone.utc) + timedelta(days=5),
                "api_token": "tb_secret_token_alice",
            },
            "auth_existing_2": {
                "email": "bob@example.com",
                "auth_id": "auth_existing_2",
                "plan_name": "Pro",
                "premium_expires_at": datetime.now(timezone.utc) + timedelta(days=40),
                "api_token": "tb_secret_token_bob",
            },
        }
        self.removed_ids: list[str] = []

    async def get_vendor_account(self) -> VendorAccountInfo:
        return VendorAccountInfo(
            vendor_id="vendor_test_1",
            vendor_email="vendor@example.com",
            vendor_status="active",
            plan_name="Pro",
            users_allowed=10,
            current_users=len(self.accounts),
            can_register_new=True,
            can_generate_vouchers=True,
            paid_until=datetime.now(timezone.utc) + timedelta(days=40),
        )

    async def get_vendor_accounts(self) -> list[TorBoxCustomerRecord]:
        return [
            TorBoxCustomerRecord(
                email=item["email"],
                auth_id=item["auth_id"],
                plan_name=item["plan_name"],
                premium_expires_at=item["premium_expires_at"],
                api_token=None,  # Matches real /getaccounts which omits api_token
            )
            for item in self.accounts.values()
        ]

    async def get_vendor_account_by_id(self, auth_id: str) -> TorBoxCustomerRecord:
        item = self.accounts[auth_id]
        return TorBoxCustomerRecord(
            email=item["email"],
            auth_id=item["auth_id"],
            plan_name=item["plan_name"],
            premium_expires_at=item["premium_expires_at"],
            api_token=item["api_token"],
        )

    async def register_vendor_user(self, email: str, *, extra_payload=None) -> TorBoxRegisterResult:
        auth_id = f"auth_new_{len(self.accounts) + 1}"
        api_token = f"tb_secret_token_{auth_id}"
        self.accounts[auth_id] = {
            "email": email.lower(),
            "auth_id": auth_id,
            "plan_name": "Pro",
            "premium_expires_at": datetime.now(timezone.utc) + timedelta(days=40),
            "api_token": api_token,
        }
        return TorBoxRegisterResult(
            email=email.lower(),
            auth_id=auth_id,
            password="Generated-Pass-123!",
            account_existed=False,
            api_token=None,  # Forces provision flow to call get_vendor_account_by_id
        )

    async def remove_vendor_user(self, auth_id: str) -> dict:
        self.removed_ids.append(auth_id)
        self.accounts.pop(auth_id, None)
        return {"removed": True, "auth_id": auth_id}


class FakeStremioClient(StremioClient):
    """Deterministic in-memory Stremio API client for integration tests."""

    def __init__(self) -> None:
        super().__init__()
        self.users: dict[str, dict] = {}
        self.collections: dict[str, list[dict]] = {}

    async def register(self, email: str, password: str) -> StremioAuthResult:
        key = email.strip().lower()
        if key in self.users:
            raise StremioAPIError("User already exists", already_exists=True)
        auth_key = f"stremio_auth_{len(self.users) + 1}"
        self.users[key] = {"email": key, "password": password, "auth_key": auth_key}
        self.collections[auth_key] = [
            {
                "transportUrl": "https://v3-cinemeta.strem.io/manifest.json",
                "manifest": {"id": "com.linvo.cinemeta", "name": "Cinemeta"},
                "flags": {"official": True, "protected": True},
            },
            {
                "transportUrl": "https://watchhub.strem.io/manifest.json",
                "manifest": {"id": "com.linvo.stremio.watchhub", "name": "WatchHub"},
                "flags": {"official": True},
            },
        ]
        return StremioAuthResult(auth_key=auth_key, email=key, user_id=f"u_{len(self.users)}")

    async def login(self, email: str, password: str) -> StremioAuthResult:
        key = email.strip().lower()
        user = self.users.get(key)
        if not user or user["password"] != password:
            raise StremioAPIError("User not found or wrong password", invalid_credentials=True)
        return StremioAuthResult(auth_key=user["auth_key"], email=key, user_id="u_existing")

    async def get_addon_collection(self, auth_key: str) -> list[dict]:
        return list(self.collections.get(auth_key, []))

    async def set_addon_collection(self, auth_key: str, addons: list[dict]) -> None:
        self.collections[auth_key] = list(addons)

    async def fetch_manifest(self, manifest_url: str) -> dict:
        if "torrentio" in manifest_url.lower():
            return {"id": "com.stremio.torrentio.addon", "name": "Torrentio", "version": "0.0.15"}
        return {"id": "com.torbox.official", "name": "TorBox Official", "version": "1.0.0"}


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        database_url="sqlite+aiosqlite:///:memory:",
        torbox_vendor_api_key="tb_vendor_test_key",
        torbox_mock_mode=False,
        fernet_encryption_key=Fernet.generate_key().decode("utf-8"),
        admin_email="admin@test.local",
        admin_password="super-secret-password",
        jwt_secret_key="test-jwt-secret-key-at-least-32-bytes-long",
        torbox_min_request_interval_seconds=0.0,
    )


@pytest_asyncio.fixture
async def api_client(test_settings: Settings) -> AsyncIterator[tuple[AsyncClient, FakeTorBoxVendorClient]]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_factory() as db:
        await ensure_default_templates(db, test_settings)

    app = create_app()
    fake_torbox = FakeTorBoxVendorClient(test_settings)
    aio_client = AIOStreamsClient()
    fake_stremio = FakeStremioClient()
    app.state.torbox_client = fake_torbox
    app.state.aiostreams_client = aio_client
    app.state.stremio_client = fake_stremio

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, fake_torbox

    await fake_torbox.aclose()
    await aio_client.aclose()
    await fake_stremio.aclose()
    await engine.dispose()
