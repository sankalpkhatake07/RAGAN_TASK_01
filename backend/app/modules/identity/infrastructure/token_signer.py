"""RS256 JWT access-token signer (SECURITY.md §1).

Uses PyJWT's `cryptography`-backed RS256 support. The `kid` header value
is a configured string, not derived from the key itself — this is what
lets `SECURITY.md` §3's future multi-key rotation add a second key and
select between them by `kid` without changing how tokens already in
flight are verified.
"""

from datetime import timedelta
from typing import Any
from uuid import UUID

import jwt

from app.modules.identity.domain.exceptions import InvalidAccessTokenError
from app.modules.identity.domain.ports.security import AccessTokenClaims, TokenSignerPort
from app.shared.utils.datetime_utils import utc_now
from app.shared.utils.id_utils import generate_entity_id


class PyJwtRs256TokenSigner(TokenSignerPort):
    """RS256-signed JWT access tokens backed by PyJWT."""

    def __init__(self, *, private_key: str, public_key: str, key_id: str, issuer: str) -> None:
        self._private_key = private_key
        self._public_key = public_key
        self._key_id = key_id
        self._issuer = issuer

    def issue_access_token(
        self,
        *,
        user_id: UUID,
        tenant_id: UUID | None,
        session_id: UUID,
        permissions: frozenset[str],
        ttl: timedelta,
    ) -> str:
        now = utc_now()
        payload: dict[str, Any] = {
            "sub": str(user_id),
            "tenant_id": str(tenant_id) if tenant_id else None,
            "session_id": str(session_id),
            "permissions": sorted(permissions),
            "jti": str(generate_entity_id()),
            "iat": now,
            "exp": now + ttl,
            "iss": self._issuer,
        }
        return jwt.encode(
            payload,
            self._private_key,
            algorithm="RS256",
            headers={"kid": self._key_id},
        )

    def verify_access_token(self, token: str) -> AccessTokenClaims:
        try:
            payload = jwt.decode(
                token,
                self._public_key,
                algorithms=["RS256"],
                issuer=self._issuer,
                options={"require": ["sub", "session_id", "exp", "iat", "jti"]},
            )
        except jwt.PyJWTError as exc:
            raise InvalidAccessTokenError("Access token failed verification") from exc

        try:
            return AccessTokenClaims(
                user_id=UUID(payload["sub"]),
                tenant_id=UUID(payload["tenant_id"]) if payload.get("tenant_id") else None,
                session_id=UUID(payload["session_id"]),
                permissions=frozenset(payload.get("permissions", [])),
                token_id=payload["jti"],
            )
        except (KeyError, ValueError) as exc:
            raise InvalidAccessTokenError("Access token payload malformed") from exc

    def decode_unverified_for_logging(self, token: str) -> dict[str, Any]:
        try:
            payload: dict[str, Any] = jwt.decode(
                token, options={"verify_signature": False, "verify_exp": False}
            )
            return payload
        except jwt.PyJWTError:
            return {}
