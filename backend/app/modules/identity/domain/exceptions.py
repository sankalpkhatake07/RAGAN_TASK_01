"""Identity-module exceptions.

All subclass `app.domain.exceptions` base types (CODING_STANDARDS.md §5) so
the shared exception handler (`app.api.exception_handlers`) maps them to
the correct HTTP status automatically via `isinstance` — no per-module
handler registration needed.
"""

from app.domain.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
    RateLimitedError,
    ValidationError,
)


class WeakEmailError(ValidationError):
    """Raised when an email address fails format validation."""

    code = "INVALID_EMAIL"


class PasswordPolicyViolationError(ValidationError):
    """Raised when a candidate password fails the configured policy."""

    code = "WEAK_PASSWORD"


class EmailAlreadyRegisteredError(ConflictError):
    """Raised on registration with an email that already has an account."""

    code = "EMAIL_ALREADY_REGISTERED"


class InvalidCredentialsError(AuthenticationError):
    """Raised for a failed login (wrong email or password) — deliberately
    the same error for both cases, so the API never discloses which one
    was wrong."""

    code = "INVALID_CREDENTIALS"


class AccountLockedError(AuthenticationError):
    """Raised when login is attempted against a locked account."""

    code = "ACCOUNT_LOCKED"

    def __init__(self, message: str, *, retry_after_seconds: int) -> None:
        self.retry_after_seconds = retry_after_seconds
        super().__init__(message)


class EmailNotVerifiedError(AuthorizationError):
    """Raised when an action requires a verified email and the account has none.

    `AuthorizationError` (403), not `AuthenticationError` — the principal
    is known and authenticated; a business rule blocks the specific action.
    """

    code = "EMAIL_NOT_VERIFIED"


class InvalidAccessTokenError(AuthenticationError):
    """Raised when a presented JWT access token fails signature/expiry verification."""

    code = "INVALID_ACCESS_TOKEN"


class InvalidRefreshTokenError(AuthenticationError):
    """Raised when a presented refresh token is missing, expired, or already revoked."""

    code = "INVALID_REFRESH_TOKEN"


class RefreshTokenReuseDetectedError(AuthenticationError):
    """Raised when a *previously revoked* refresh token is presented again —
    a signal of token theft; triggers full session-family revocation."""

    code = "TOKEN_REUSE_DETECTED"


class InvalidTokenError(ValidationError):
    """Raised for a malformed/expired/already-used email-verification or
    password-reset token."""

    code = "INVALID_TOKEN"


class SessionNotFoundError(NotFoundError):
    """Raised when a referenced session does not exist or does not belong to the caller."""

    code = "SESSION_NOT_FOUND"


class RoleNotFoundError(NotFoundError):
    """Raised when a referenced role name does not exist."""

    code = "ROLE_NOT_FOUND"


class UserNotFoundError(NotFoundError):
    """Raised when a referenced user does not exist."""

    code = "USER_NOT_FOUND"


class InsufficientPermissionError(AuthorizationError):
    """Raised when an authenticated principal lacks a required permission."""

    code = "INSUFFICIENT_PERMISSION"


class LoginRateLimitedError(RateLimitedError):
    """Raised when the login-specific rate limit (API_SPEC.md §2) is exceeded."""

    code = "LOGIN_RATE_LIMITED"
