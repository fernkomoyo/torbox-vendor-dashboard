from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import AsyncSessionLocal, Base, engine
from app.routers import audit_logs, auth, billing, customers, dashboard, messaging, templates
from app.services.aiostreams import AIOStreamsClient
from app.services.rate_limiter import TorBoxRateLimiter
from app.services.stremio import StremioClient
from app.services.sync_service import ensure_default_templates
from app.services.torbox_vendor import TorBoxVendorClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    # Create tables if running locally without running Alembic first (Alembic handles prod migrations)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        await ensure_default_templates(db, settings)

    rate_limiter = TorBoxRateLimiter(
        min_interval_seconds=settings.torbox_min_request_interval_seconds,
        write_limit_per_hour=settings.torbox_write_rate_limit_per_hour,
    )
    torbox_client = TorBoxVendorClient(settings=settings, rate_limiter=rate_limiter)
    aiostreams_client = AIOStreamsClient()
    stremio_client = StremioClient()
    app.state.torbox_client = torbox_client
    app.state.aiostreams_client = aiostreams_client
    app.state.stremio_client = stremio_client

    logger.info(
        "Started %s (env=%s, mock_mode=%s)",
        settings.app_name,
        settings.environment,
        settings.torbox_mock_mode,
    )
    try:
        yield
    finally:
        await torbox_client.aclose()
        await aiostreams_client.aclose()
        await stremio_client.aclose()
        await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router)
    app.include_router(dashboard.router)
    app.include_router(billing.router)
    app.include_router(messaging.router)
    app.include_router(customers.router)
    app.include_router(templates.router)
    app.include_router(audit_logs.router)

    @app.get("/api/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
