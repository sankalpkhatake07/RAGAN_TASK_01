"""Rate limiter port.

Per SECURITY.md §4, rate limiting is enforced per user/tenant/IP tier; the
tier policy is business/config logic added by a future module. This port
defines only the mechanism every adapter (in-memory default, future
Redis-backed) must provide.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    """Outcome of a single rate-limit check, sufficient to populate the
    `X-RateLimit-*` response headers (API_SPEC.md §1)."""

    allowed: bool
    limit: int
    remaining: int
    reset_after_seconds: int


class RateLimiterPort(ABC):
    """Checks and records a single request against a rate-limit policy."""

    @abstractmethod
    async def check(self, key: str, *, max_requests: int, window_seconds: int) -> RateLimitResult:
        """Record one request for `key` and return whether it is within the
        `max_requests` per `window_seconds` sliding-window policy."""
