"""Central exception → HTTP response mapping.

Per CODING_STANDARDS.md §5, route handlers never format their own error
responses — every `DomainError` subclass raised anywhere in the
application is caught here exactly once and mapped to the standard error
envelope (API_SPEC.md §1).
"""

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.schemas.envelope import ErrorBody, ErrorDetail, ErrorEnvelope
from app.core.constants import HEADER_RATE_LIMIT_RESET
from app.core.logging import get_logger
from app.domain.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    DomainError,
    NotFoundError,
    RateLimitedError,
    UpstreamUnavailableError,
    ValidationError,
)

logger = get_logger(__name__)

_STATUS_CODE_BY_EXCEPTION: dict[type[DomainError], int] = {
    NotFoundError: status.HTTP_404_NOT_FOUND,
    # `HTTP_422_UNPROCESSABLE_CONTENT` (the non-deprecated name in newer
    # Starlette) is not available on the Starlette version this project's
    # pinned `fastapi = "^0.115.0"` range actually resolves to (0.46.2, no
    # such attribute) — using it broke `poetry install` from the committed
    # lock file even though it worked against an unpinned, newer ambient
    # install. Stick with the deprecated-but-present name until the
    # fastapi/starlette floor is bumped past a version that has both.
    ValidationError: status.HTTP_422_UNPROCESSABLE_ENTITY,
    ConflictError: status.HTTP_409_CONFLICT,
    AuthenticationError: status.HTTP_401_UNAUTHORIZED,
    AuthorizationError: status.HTTP_403_FORBIDDEN,
    RateLimitedError: status.HTTP_429_TOO_MANY_REQUESTS,
    UpstreamUnavailableError: status.HTTP_503_SERVICE_UNAVAILABLE,
}


def _correlation_id_from(request: Request) -> str:
    return str(getattr(request.state, "correlation_id", ""))


def _envelope_response(
    *,
    status_code: int,
    code: str,
    message: str,
    correlation_id: str,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    envelope = ErrorEnvelope(
        error=ErrorBody(code=code, message=message, correlation_id=correlation_id)
    )
    return JSONResponse(
        status_code=status_code,
        content=envelope.model_dump(mode="json"),
        headers=headers,
    )


def _status_code_for(exc: DomainError) -> int:
    """Resolve the HTTP status for `exc`, honoring subclasses.

    Business modules are explicitly encouraged (CODING_STANDARDS.md §5,
    `app.domain.exceptions` docstring) to subclass these base exception
    types (e.g., `QuestionNotFoundError(NotFoundError)`). An exact-type
    dict lookup (`dict.get(type(exc), ...)`) would miss every such
    subclass and silently fall back to 500, so this walks `isinstance`
    checks instead, which respects the class hierarchy.
    """

    for exc_type, status_code in _STATUS_CODE_BY_EXCEPTION.items():
        if isinstance(exc, exc_type):
            return status_code
    return status.HTTP_500_INTERNAL_SERVER_ERROR


async def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
    """Map any `DomainError` subclass to its corresponding HTTP status and envelope."""

    status_code = _status_code_for(exc)
    correlation_id = _correlation_id_from(request)

    logger.warning(
        "domain_error",
        error_code=exc.code,
        message=exc.message,
        status_code=status_code,
        correlation_id=correlation_id,
    )

    headers: dict[str, str] | None = None
    if isinstance(exc, RateLimitedError):
        headers = {HEADER_RATE_LIMIT_RESET: str(exc.retry_after_seconds)}

    return _envelope_response(
        status_code=status_code,
        code=exc.code,
        message=exc.message,
        correlation_id=correlation_id,
        headers=headers,
    )


async def request_validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Map FastAPI/Pydantic request validation failures to the standard envelope."""

    correlation_id = _correlation_id_from(request)
    details = [
        ErrorDetail(
            field=".".join(str(part) for part in error["loc"]),
            message=error["msg"],
        )
        for error in exc.errors()
    ]

    logger.warning(
        "request_validation_error",
        error_count=len(details),
        correlation_id=correlation_id,
    )

    envelope = ErrorEnvelope(
        error=ErrorBody(
            code="VALIDATION_ERROR",
            message="Request validation failed",
            details=details,
            correlation_id=correlation_id,
        )
    )
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=envelope.model_dump(mode="json"),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Last-resort handler: log full detail server-side, return an opaque 500 to the client.

    Never leaks internal error detail to the client (SECURITY.md §4).
    """

    correlation_id = _correlation_id_from(request)
    logger.error(
        "unhandled_exception",
        exception_type=type(exc).__name__,
        correlation_id=correlation_id,
        exc_info=exc,
    )
    return _envelope_response(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        code="INTERNAL_ERROR",
        message="An unexpected error occurred",
        correlation_id=correlation_id,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register every exception handler on the FastAPI app instance.

    Starlette's `add_exception_handler` is typed as accepting a handler for
    the base `Exception` type; registering a handler narrowed to a specific
    subclass is the documented, standard FastAPI pattern but is not
    expressible as a variance-safe type, hence the targeted ignores below
    (the one permitted `Any`-adjacent boundary per CODING_STANDARDS.md §10).
    """

    app.add_exception_handler(DomainError, domain_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(
        RequestValidationError,
        request_validation_error_handler,  # type: ignore[arg-type]
    )
    app.add_exception_handler(Exception, unhandled_exception_handler)
