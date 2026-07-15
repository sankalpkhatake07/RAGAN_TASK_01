"""Security response headers middleware.

Baseline defense-in-depth headers (SECURITY.md §4/§11 OWASP alignment)
applied uniformly to every response, independent of any per-route logic.
"""

from collections.abc import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import Response

_SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
}


async def security_headers_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Attach a fixed set of security headers to every response."""

    response = await call_next(request)
    for header_name, header_value in _SECURITY_HEADERS.items():
        response.headers[header_name] = header_value
    return response
