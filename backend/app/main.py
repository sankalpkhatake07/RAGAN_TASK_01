"""Application factory — the composition root's entry point.

Wires configuration, logging, telemetry, middleware, exception handlers,
and routers into a single FastAPI instance. No business logic lives here;
this file only assembles pieces defined elsewhere (ARCHITECTURE.md §6).
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app.api.exception_handlers import register_exception_handlers
from app.api.middleware.correlation_id import correlation_id_middleware
from app.api.middleware.rate_limit import rate_limit_middleware
from app.api.middleware.security_headers import security_headers_middleware
from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.constants import METRICS_ENDPOINT_PATH
from app.core.lifespan import lifespan
from app.core.metrics import prometheus_middleware, render_metrics
from app.core.telemetry import configure_telemetry
from app.modules.identity.api.middleware import authentication_middleware


def create_app() -> FastAPI:
    """Construct and fully configure the FastAPI application instance."""

    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
        docs_url="/api/v1/docs" if not settings.is_production else None,
        openapi_url="/api/v1/openapi.json" if not settings.is_production else None,
    )

    # Middleware executes in reverse registration order for requests
    # (last-added runs first); security headers wrap everything, rate
    # limiting and correlation-ID resolution happen before routing.
    if settings.cors_allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_allowed_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    if settings.prometheus_enabled:
        app.add_middleware(BaseHTTPMiddleware, dispatch=prometheus_middleware)

    # Execution order (last-added runs first on a request): correlation_id
    # -> security_headers -> authentication -> rate_limit -> prometheus ->
    # CORS -> router. Authentication runs after correlation_id/security
    # headers (so its own error responses carry both) and before the
    # global rate limiter (so an invalid-token request still consumes a
    # rate-limit slot as normal request traffic).
    app.add_middleware(BaseHTTPMiddleware, dispatch=rate_limit_middleware)
    app.add_middleware(BaseHTTPMiddleware, dispatch=authentication_middleware)
    app.add_middleware(BaseHTTPMiddleware, dispatch=security_headers_middleware)
    app.add_middleware(BaseHTTPMiddleware, dispatch=correlation_id_middleware)

    register_exception_handlers(app)
    configure_telemetry(app, settings)

    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)

    if settings.prometheus_enabled:

        @app.get(METRICS_ENDPOINT_PATH, include_in_schema=False)
        async def metrics() -> Response:
            return render_metrics()

    return app


app = create_app()
