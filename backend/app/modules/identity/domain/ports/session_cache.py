"""Session revocation cache port.

Backs the fast-path denylist `AuthenticationMiddleware` checks on every
authenticated request, per this milestone's design §2/§6: PostgreSQL
(`sessions.revoked_at`) is the source of truth, Redis is a TTL-bounded
cache making revocation take effect immediately instead of only at the
access token's natural 15-minute expiry.
"""

from abc import ABC, abstractmethod
from datetime import timedelta
from uuid import UUID


class SessionRevocationCachePort(ABC):
    @abstractmethod
    async def deny(self, session_id: UUID, *, ttl: timedelta) -> None:
        """Mark `session_id` as revoked for at least `ttl` (the access-token max lifetime)."""

    @abstractmethod
    async def is_denied(self, session_id: UUID) -> bool:
        """Return whether `session_id` has been explicitly revoked."""
