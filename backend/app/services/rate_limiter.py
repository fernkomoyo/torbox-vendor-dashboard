from __future__ import annotations

import asyncio
import time
from collections import deque
from dataclasses import dataclass
from typing import Any


class HourlyRateLimitExceeded(RuntimeError):
    """Raised when the TorBox 15/hour write quota would be exceeded."""

    def __init__(self, retry_after_seconds: float, limit: int) -> None:
        self.retry_after_seconds = max(1, int(retry_after_seconds))
        self.limit = limit
        super().__init__(
            f"TorBox write rate limit reached ({limit}/hour). "
            f"Retry in ~{self.retry_after_seconds} seconds."
        )


@dataclass(slots=True)
class RateLimitSnapshot:
    min_interval_seconds: float
    write_limit_per_hour: int
    writes_used_last_hour: int
    writes_remaining_this_hour: int
    next_write_available_in_seconds: int


class TorBoxRateLimiter:
    """
    In-process async rate limiter enforcing TorBox Vendors API limits:
      1. Global minimum spacing between all vendor requests (default: 1.1s for 1 req/sec cap).
      2. Rolling 1-hour window cap on register/mutation endpoints (default: 15 requests/hour).
    """

    def __init__(
        self,
        min_interval_seconds: float = 1.1,
        write_limit_per_hour: int = 15,
        window_seconds: float = 3600.0,
    ) -> None:
        self.min_interval_seconds = min_interval_seconds
        self.write_limit_per_hour = write_limit_per_hour
        self.window_seconds = window_seconds
        self._lock = asyncio.Lock()
        self._last_request_monotonic: float | None = None
        self._write_timestamps: deque[float] = deque()

    def _prune_old_writes(self, now: float) -> None:
        cutoff = now - self.window_seconds
        while self._write_timestamps and self._write_timestamps[0] <= cutoff:
            self._write_timestamps.popleft()

    async def acquire(self, *, is_write: bool = False) -> None:
        """Wait for spacing slot and verify/consume hourly write quota."""
        async with self._lock:
            now = time.monotonic()

            # Check hourly write quota BEFORE waiting so callers get fast 429 feedback
            if is_write:
                self._prune_old_writes(now)
                if len(self._write_timestamps) >= self.write_limit_per_hour:
                    oldest = self._write_timestamps[0]
                    retry_after = (oldest + self.window_seconds) - now
                    raise HourlyRateLimitExceeded(
                        retry_after_seconds=retry_after,
                        limit=self.write_limit_per_hour,
                    )

            # Enforce minimum spacing across all TorBox API requests
            if self._last_request_monotonic is not None:
                elapsed = now - self._last_request_monotonic
                wait_time = self.min_interval_seconds - elapsed
                if wait_time > 0:
                    await asyncio.sleep(wait_time)
                    now = time.monotonic()

            self._last_request_monotonic = now

            if is_write:
                self._prune_old_writes(now)
                self._write_timestamps.append(now)

    def snapshot(self) -> dict[str, Any]:
        now = time.monotonic()
        self._prune_old_writes(now)
        used = len(self._write_timestamps)
        remaining = max(0, self.write_limit_per_hour - used)
        next_in = 0
        if remaining == 0 and self._write_timestamps:
            next_in = max(1, int((self._write_timestamps[0] + self.window_seconds) - now))

        return {
            "min_interval_seconds": self.min_interval_seconds,
            "write_limit_per_hour": self.write_limit_per_hour,
            "writes_used_last_hour": used,
            "writes_remaining_this_hour": remaining,
            "next_write_available_in_seconds": next_in,
        }
