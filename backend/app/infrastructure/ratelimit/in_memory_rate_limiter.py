"""In-memory sliding-window rate limiter — the default `RateLimiterPort` adapter.

This is a fully functional sliding-window implementation, not a stub: it
genuinely tracks and rejects requests over the configured threshold. Its
one documented limitation is that state is per-process, so a
multi-replica deployment enforces the limit per-pod rather than globally
— acceptable for Milestone 1 (no authenticated tiers exist yet to make
that limitation user-visible) and explicitly intended to be replaced by a
Redis-backed adapter behind the same `RateLimiterPort` (DATABASE.md §10
`ratelimit:{tier}:{key}`) when the Identity & Access module lands, with no
change required at any call site.
"""

import asyncio
import time
from collections import deque

from app.domain.ports.rate_limiter_port import RateLimiterPort, RateLimitResult


class InMemorySlidingWindowRateLimiter(RateLimiterPort):
    """Tracks request timestamps per key in a bounded deque per key."""

    def __init__(self, *, max_requests: int, window_seconds: int) -> None:
        self._default_max_requests = max_requests
        self._default_window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = asyncio.Lock()

    async def check(
        self, key: str, *, max_requests: int | None = None, window_seconds: int | None = None
    ) -> RateLimitResult:
        effective_max = max_requests if max_requests is not None else self._default_max_requests
        effective_window = (
            window_seconds if window_seconds is not None else self._default_window_seconds
        )

        async with self._lock:
            now = time.monotonic()
            window_start = now - effective_window
            timestamps = self._hits.setdefault(key, deque())

            while timestamps and timestamps[0] < window_start:
                timestamps.popleft()

            allowed = len(timestamps) < effective_max
            if allowed:
                timestamps.append(now)

            remaining = max(effective_max - len(timestamps), 0)
            reset_after = (
                int(effective_window - (now - timestamps[0])) if timestamps else effective_window
            )

            return RateLimitResult(
                allowed=allowed,
                limit=effective_max,
                remaining=remaining,
                reset_after_seconds=max(reset_after, 0),
            )
