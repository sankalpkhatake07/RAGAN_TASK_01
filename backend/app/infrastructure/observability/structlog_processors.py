"""Custom structlog processors not provided out of the box by the library."""

from structlog.types import EventDict

from app.core.telemetry import get_current_trace_id


def drop_color_message_key(_logger: object, _method_name: str, event_dict: EventDict) -> EventDict:
    """Remove the duplicate `color_message` key uvicorn's access logger injects.

    Without this, every uvicorn access log line carries both a plain
    `event` message and an ANSI-colored duplicate `color_message`, which is
    redundant noise once rendered as JSON (CODING_STANDARDS.md §6).
    """

    event_dict.pop("color_message", None)
    return event_dict


def add_trace_context(_logger: object, _method_name: str, event_dict: EventDict) -> EventDict:
    """Attach the active OpenTelemetry trace ID to the log event, if tracing is active.

    Correlates structured logs with distributed traces (API_SPEC.md §16)
    without every call site importing OpenTelemetry directly.
    """

    trace_id = get_current_trace_id()
    if trace_id is not None:
        event_dict["trace_id"] = trace_id
    return event_dict
