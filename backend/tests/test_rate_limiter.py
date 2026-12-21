from __future__ import annotations

import time

import pytest

from app.services.rate_limiter import HourlyRateLimitExceeded, TorBoxRateLimiter


@pytest.mark.asyncio
async def test_min_interval_spacing() -> None:
    limiter = TorBoxRateLimiter(min_interval_seconds=0.05, write_limit_per_hour=5)
    t0 = time.monotonic()
    await limiter.acquire(is_write=False)
    await limiter.acquire(is_write=False)
    elapsed = time.monotonic() - t0
    assert elapsed >= 0.045


@pytest.mark.asyncio
async def test_hourly_write_cap_enforced() -> None:
    limiter = TorBoxRateLimiter(min_interval_seconds=0.0, write_limit_per_hour=2, window_seconds=60.0)
    await limiter.acquire(is_write=True)
    await limiter.acquire(is_write=True)

    snap = limiter.snapshot()
    assert snap["writes_used_last_hour"] == 2
    assert snap["writes_remaining_this_hour"] == 0

    with pytest.raises(HourlyRateLimitExceeded) as exc_info:
        await limiter.acquire(is_write=True)
    assert exc_info.value.limit == 2
    assert exc_info.value.retry_after_seconds >= 1
