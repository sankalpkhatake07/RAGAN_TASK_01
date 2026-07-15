"""Cryptographic ports: password hashing and JWT signing.

Kept out of the domain's pure logic (hashing/signing need real crypto
libraries) but the *contract* is still domain-owned, per ARCHITECTURE.md
§5 — application code depends on these interfaces, never on `argon2` or
`jwt` directly.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID


class PasswordHasherPort(ABC):
    """Hashes and verifies passwords. SECURITY.md §1: Argon2id preferred."""

    @abstractmethod
    def hash(self, plaintext: str) -> str:
        """Return a salted hash encoding algorithm + parameters + salt + digest."""

    @abstractmethod
    def verify(self, plaintext: str, password_hash: str) -> bool:
        """Return whether `plaintext` matches `password_hash`.

        Implementations use the underlying library's constant-time
        comparison internally (argon2-cffi's `verify` does this) — callers
        never compare hashes themselves.
        """

    @abstractmethod
    def needs_rehash(self, password_hash: str) -> bool:
        """Return whether `password_hash` was produced with outdated
        parameters and should be re-hashed on next successful login."""


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    """Decoded, verified access-token payload handed to the API layer."""

    user_id: UUID
    tenant_id: UUID | None
    session_id: UUID
    permissions: frozenset[str]
    token_id: str


class TokenSignerPort(ABC):
    """Signs and verifies RS256 JWT access tokens (SECURITY.md §1)."""

    @abstractmethod
    def issue_access_token(
        self,
        *,
        user_id: UUID,
        tenant_id: UUID | None,
        session_id: UUID,
        permissions: frozenset[str],
        ttl: timedelta,
    ) -> str:
        """Return a signed JWT access token."""

    @abstractmethod
    def verify_access_token(self, token: str) -> AccessTokenClaims:
        """Verify signature and expiry, and return the decoded claims.

        Raises `app.domain.exceptions.AuthorizationError` (via
        `app.modules.identity.domain.exceptions`) for any invalid,
        expired, or malformed token rather than returning `None` —
        an invalid token is always an error, never a valid "no claims"
        state a caller might forget to check.
        """

    @abstractmethod
    def decode_unverified_for_logging(self, token: str) -> dict[str, Any]:
        """Best-effort decode without signature verification, for audit
        logging only (e.g. logging *which* token_id was replayed on a
        reuse-detection event) — never used for authorization decisions."""
