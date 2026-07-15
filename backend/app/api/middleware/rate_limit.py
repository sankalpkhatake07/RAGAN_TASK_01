"""Rate limiting middleware.

Wraps the `RateLimiterPort` (app.domain.ports.rate_limiter_port) resolved
from the request's composition root — the middleware itself contains no
limiting logic, only the HTTP-facing concerns of keying, headers, and the
429 response (SECURITY.md §4, API_SPEC.md §1). Keyed by client IP for now
since no authenticated principal/tenant exists yet in Milestone 1; the key
strategy becomes tier/user/tenant-aware once Identity & Access lands,
without this middleware changing.
"""

from collections.abc import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.constants import (
    HEADER_RATE_LIMIT_LIMIT,
    HEADER_RATE_LIMIT_REMAINING,
    HEADER_RATE_LIMIT_RESET,
)
from app.domain.exceptions import RateLimitedError


def _resolve_client_key(request: Request) -> str:
    """Resolve the rate-limit key for the requesting client.

    Prefers `X-Forwarded-For`'s first (left-most, client-supplied) hop
    over `request.client.host`, since the deployment target is behind a
    Kubernetes ingress (ARCHITECTURE.md §23) — without this, every
    external client would collapse onto the single ingress IP as seen by
    `request.client.host`, making the rate limit apply to the whole
    cluster's traffic instead of per caller.

    This trusts `X-Forwarded-For` unconditionally, which is only safe
    when the edge proxy is the sole path to this service and strips/
    overwrites any client-supplied `X-Forwarded-For` before forwarding
    (true for the standard ingress topology here); a direct-internet-facing
    deployment must not reuse this function without an explicit trusted-
    proxy allowlist, or a client can forge the header to evade limiting.
    """

    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def rate_limit_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Enforce the default rate-limit policy for the requesting client."""

    container = request.app.state.container
    settings = container.settings

    if not settings.rate_limit_enabled:
        return await call_next(request)

    rate_limit_key = f"ip:{_resolve_client_key(request)}"

    result = await container.rate_limiter.check(
        rate_limit_key,
        max_requests=settings.rate_limit_default_max_requests,
        window_seconds=settings.rate_limit_default_window_seconds,
    )

    if not result.allowed:
        error = RateLimitedError(
            "Rate limit exceeded", retry_after_seconds=result.reset_after_seconds
        )
        response: Response = JSONResponse(
            status_code=429,
            content={
                "error": {
                    "code": error.code,
                    "message": error.message,
                    "details": [],
                    "correlation_id": str(getattr(request.state, "correlation_id", "")),
                }
            },
        )
    else:
        response = await call_next(request)

    response.headers[HEADER_RATE_LIMIT_LIMIT] = str(result.limit)
    response.headers[HEADER_RATE_LIMIT_REMAINING] = str(result.remaining)
    response.headers[HEADER_RATE_LIMIT_RESET] = str(result.reset_after_seconds)
    return response
