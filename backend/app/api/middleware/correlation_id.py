"""Correlation-ID and request-ID middleware.

Per API_SPEC.md §1: `X-Correlation-Id` is client-supplied or
server-generated, echoed on the response, and bound into structlog's
contextvars so every log line emitted during this request carries it
without explicit plumbing (CODING_STANDARDS.md §6).
"""

from collections.abc import Awaitable, Callable

import structlog
from starlette.requests import Request
from starlette.responses import Response

from app.core.constants import HEADER_CORRELATION_ID, HEADER_REQUEST_ID
from app.domain.value_objects import CorrelationId
from app.shared.utils.id_utils import generate_entity_id


async def correlation_id_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Resolve/generate the correlation and request IDs for this request."""

    raw_correlation_id = request.headers.get(HEADER_CORRELATION_ID)
    try:
        correlation_id = (
            CorrelationId.parse(raw_correlation_id) if raw_correlation_id else CorrelationId.new()
        )
    except ValueError:
        correlation_id = CorrelationId.new()

    request_id = generate_entity_id()

    request.state.correlation_id = correlation_id
    request.state.request_id = request_id

    structlog.contextvars.bind_contextvars(
        correlation_id=str(correlation_id),
        request_id=str(request_id),
    )
    try:
        response = await call_next(request)
    finally:
        structlog.contextvars.unbind_contextvars("correlation_id", "request_id")

    response.headers[HEADER_CORRELATION_ID] = str(correlation_id)
    response.headers[HEADER_REQUEST_ID] = str(request_id)
    return response
