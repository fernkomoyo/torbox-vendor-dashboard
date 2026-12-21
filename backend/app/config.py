from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables / .env file."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "TorBox Vendor & Stremio Dashboard"
    environment: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:3000"]
    )

    # Database (Supabase PostgreSQL or local PostgreSQL)
    # Use postgresql+asyncpg://user:pass@host:5432/dbname for async SQLAlchemy.
    database_url: str = "postgresql+asyncpg://postgres:postgres@db:5432/torbox_vendor"
    database_echo: bool = False

    # TorBox Vendors API
    torbox_api_base_url: str = "https://api.torbox.app"
    torbox_vendor_api_key: str = ""
    torbox_request_timeout_seconds: float = 20.0
    torbox_max_retries: int = 3

    # TorBox Rate Limits (official vendor limits: 1 req/sec general, 15/hr register/mutations)
    torbox_min_request_interval_seconds: float = 1.1
    torbox_write_rate_limit_per_hour: int = 15

    # TorBox Remove / Unlink endpoint configuration
    # NOTE: Verify the exact remove/unlink path, HTTP method, and payload key against
    # your live TorBox Vendor tier docs, as endpoint shape can vary by vendor tier.
    torbox_remove_user_path: str = "/v1/api/vendors/removeaccount"
    torbox_remove_user_method: Literal["POST", "DELETE"] = "POST"
    torbox_remove_user_id_field: str = "user_auth_id"

    # Optional: set True ONLY for local UI demos without a live TorBox vendor key.
    torbox_mock_mode: bool = False

    # Encryption at rest (Fernet URL-safe base64 32-byte key)
    # Generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    fernet_encryption_key: str = ""

    # Admin Authentication (Local JWT + optional Supabase Auth JWT validation)
    admin_email: str = "admin@example.com"
    admin_password: str = "changeme-admin-password"
    admin_password_hash: str = ""  # Optional Argon2 hash; takes precedence over admin_password if set
    jwt_secret_key: str = "change-this-jwt-secret-in-production-min-32-chars"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720  # 12 hours

    # Optional Supabase JWT secret (if authenticating via Supabase Auth Bearer tokens)
    supabase_jwt_secret: str = ""
    supabase_jwt_audience: str = "authenticated"

    # Stremio Addon Defaults
    aiostreams_base_url: str = "https://aiostreams.elfhosted.com"
    default_addon_template_name: str = "AIOStreams (TorBox)"
    default_addon_manifest_template: str = (
        "https://aiostreams.elfhosted.com/stremio/{api_token}/manifest.json"
    )
    expiring_soon_days: int = 7

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        if isinstance(value, str):
            raw = value.strip()
            if raw.startswith("["):
                import json

                return json.loads(raw)
            return [origin.strip() for origin in raw.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        return ["http://localhost:5173"]

    @property
    def sync_database_url(self) -> str:
        """Convert async DB URL to sync URL for Alembic migrations."""
        if self.database_url.startswith("postgresql+asyncpg://"):
            return self.database_url.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
        if self.database_url.startswith("sqlite+aiosqlite://"):
            return self.database_url.replace("sqlite+aiosqlite://", "sqlite://", 1)
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
