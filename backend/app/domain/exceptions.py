"""Domain/application exception hierarchy.

Per CODING_STANDARDS.md §5, domain/application code raises specific, typed
exceptions rather than a generic `Exception`; a single API-layer handler
(`app.api.exception_handlers`) maps every exception here to the standard
error envelope (API_SPEC.md §1) and an HTTP status code. Business-specific
exceptions (e.g., `AnswerGenerationFailed`) are added by the module that
owns that use case and subclass one of these base types.
"""

from typing import Any


class DomainError(Exception):
    """Base class for every exception raised by domain/application code.

    Carries a machine-readable `code` (matching the API error envelope's
    `error.code` field) and optional structured `details`, so the mapping
    to an HTTP response never has to guess at either.
    """

    code: str = "DOMAIN_ERROR"

    def __init__(self, message: str, *, details: list[dict[str, Any]] | None = None) -> None:
        self.message = message
        self.details = details or []
        super().__init__(message)


class NotFoundError(DomainError):
    """Raised when a requested resource does not exist (maps to HTTP 404)."""

    code = "NOT_FOUND"


class ValidationError(DomainError):
    """Raised for semantic validation failures beyond schema-level checks (maps to HTTP 422)."""

    code = "VALIDATION_ERROR"


class ConflictError(DomainError):
    """Raised for state conflicts, e.g., idempotency key reuse (maps to HTTP 409)."""

    code = "CONFLICT"


class AuthenticationError(DomainError):
    """Raised when a request has no valid principal at all — missing, malformed,
    expired, or revoked credentials (maps to HTTP 401).

    Distinct from `AuthorizationError`: this means "we don't know who you
    are"; `AuthorizationError` means "we know who you are, and the answer
    is no." Milestone 1 only had the latter because nothing yet issued
    credentials to *not have*; Milestone 2 (Identity & Access) is what
    exposed this as a real gap rather than a hypothetical one.
    """

    code = "UNAUTHENTICATED"


class AuthorizationError(DomainError):
    """Raised when an authenticated principal lacks permission for an action (maps to HTTP 403)."""

    code = "FORBIDDEN"


class RateLimitedError(DomainError):
    """Raised when a caller has exceeded their allotted rate limit (maps to HTTP 429)."""

    code = "RATE_LIMITED"

    def __init__(self, message: str, *, retry_after_seconds: int) -> None:
        self.retry_after_seconds = retry_after_seconds
        super().__init__(message)


class UpstreamUnavailableError(DomainError):
    """Raised when a required upstream dependency is unavailable (maps to HTTP 503)."""

    code = "UPSTREAM_UNAVAILABLE"
