"""OpenTelemetry tracing bootstrap.

Per API_SPEC.md §16 and DEVOPS.md §5, every request's `X-Correlation-Id` is
correlated with an OpenTelemetry trace ID for end-to-end distributed
tracing. This module wires the SDK; the correlation-ID middleware
(`app.api.middleware.correlation_id`) reads the active span to attach that
correlation, and FastAPI instrumentation creates the spans automatically.
"""

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from app.core.config import Settings


def configure_telemetry(app: FastAPI, settings: Settings) -> None:
    """Configure OpenTelemetry tracing and instrument the FastAPI app.

    No-op when `settings.otel_enabled` is False, so local development and
    environments without a collector reachable don't pay for span export
    attempts (ARCHITECTURE.md §14 feature-flag-style gating pattern).
    """

    if not settings.otel_enabled:
        return

    resource = Resource.create({SERVICE_NAME: settings.otel_service_name})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint, insecure=True)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)


def get_current_trace_id() -> str | None:
    """Return the active span's trace ID as a hex string, if tracing is active."""

    span = trace.get_current_span()
    context = span.get_span_context()
    if context is None or context.trace_id == 0:
        return None
    return format(context.trace_id, "032x")
