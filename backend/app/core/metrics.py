"""Prometheus metrics bootstrap.

Per DEVOPS.md §5, per-request and per-stage latency histograms back the
Performance Budget alerting (ARCHITECTURE.md §19). Milestone 1 wires the
HTTP-layer histogram/counter only; per-pipeline-stage histograms (OCR,
retrieval, generation) are added alongside their owning modules.
"""

import time
from collections.abc import Awaitable, Callable

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.requests import Request
from starlette.responses import Response

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests processed",
    ["method", "path", "status_code"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "path"],
)


async def prometheus_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """ASGI middleware recording per-request count and duration metrics."""

    start_time = time.perf_counter()
    response = await call_next(request)
    duration = time.perf_counter() - start_time

    # `request.scope["route"]` is only populated by the router while
    # handling the request, i.e. *inside* `call_next` — reading it before
    # that call (as an earlier version of this function did) always sees
    # `None` and silently falls back to the raw URL path, which would
    # explode Prometheus label cardinality on any parameterized route
    # (e.g. `/questions/{id}`). Read it only after `call_next` returns.
    route = request.scope.get("route")
    route_path = route.path if route is not None else request.url.path

    HTTP_REQUESTS_TOTAL.labels(
        method=request.method, path=route_path, status_code=response.status_code
    ).inc()
    HTTP_REQUEST_DURATION_SECONDS.labels(method=request.method, path=route_path).observe(duration)

    return response


def render_metrics() -> Response:
    """Render the current Prometheus metrics snapshot for the `/metrics` endpoint."""

    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
