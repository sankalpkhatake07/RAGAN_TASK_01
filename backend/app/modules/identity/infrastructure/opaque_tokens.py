"""Opaque token generation/hashing shared by refresh, email-verification,
and password-reset tokens (SECURITY.md §1).

The raw token is high-entropy (`secrets.token_urlsafe`, 256 bits) and is
only ever held in memory for the duration of the request that generates
it — everywhere it is persisted or looked up, only its SHA-256 hash is
used. Looking up by hash is a plain indexed equality query, not a
character-by-character comparison, so it is not subject to the timing
side-channel a manual string comparison would be — no additional
constant-time comparison is needed on top of the DB lookup itself.
"""

import hashlib
import secrets


def generate_opaque_token() -> str:
    """Generate a new high-entropy, URL-safe opaque token."""

    return secrets.token_urlsafe(32)


def hash_opaque_token(raw_token: str) -> str:
    """Return the SHA-256 hex digest of a raw opaque token, for storage/lookup."""

    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
