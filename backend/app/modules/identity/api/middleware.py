"""Authentication middleware: resolves *who* is asking, on every request.

This middleware never rejects a request for the *absence* of a token —
many routes are public (register, login, health, docs). It only attaches
`request.state.principal` when a valid, non-revoked token is presented.
**Authorization** (deciding whether a route requires a principal at all,
and which permission it needs) is a per-route concern expressed via
`app.modules.identity.api.dependencies.get_current_principal` /
`require_permission`, not something a blanket ASGI middleware can express
without extra per-route metadata plumbing — FastAPI's dependency
injection *is* the framework-idiomatic equivalent of "authorization
middleware" here, and is what every protected route actually declares.

The one exception: a token that *is* presented but fails verification, or
whose session has been explicitly revoked, is a hard failure handled
right here. It is built as an inline `JSONResponse` (matching
`app.api.middleware.rate_limit`'s established pattern) rather than raised
as a `DomainError` — verified empirically that exceptions raised directly
inside a `BaseHTTPMiddleware.dispatch` (as opposed to exceptions
propagating up *through* `call_next` from the router/route handlers) are
never seen by `app.add_exception_handler`-registered handlers and would
otherwise surface as an opaque 500, not the intended 401.
"""

from collections.abc import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.modules.identity.domain.exceptions import InvalidAccessTokenError


def _unauthorized(request: Request, error: InvalidAccessTokenError) -> JSONResponse:
    correlation_id = str(getattr(request.state, "correlation_id", ""))
    return JSONResponse(
        status_code=401,
        content={
            "error": {
                "code": error.code,
                "message": error.message,
                "details": [],
                "correlation_id": correlation_id,
            }
        },
    )


async def authentication_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        raw_token = auth_header.removeprefix("Bearer ").strip()
        if not raw_token:
            return _unauthorized(request, InvalidAccessTokenError("Empty bearer token"))

        container = request.app.state.container
        try:
            claims = container.token_signer.verify_access_token(raw_token)
        except InvalidAccessTokenError as exc:
            return _unauthorized(request, exc)

        if await container.session_revocation_cache.is_denied(claims.session_id):
            return _unauthorized(request, InvalidAccessTokenError("Session has been revoked"))

        request.state.principal = claims

    return await call_next(request)
