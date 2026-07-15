"""Structured logging bootstrap (structlog).

Per CODING_STANDARDS.md §6: structured (JSON) logging only, every log line
carries correlation_id/request_id via contextvars, no `print()` anywhere in
application code — this module is the single place logging is configured.
"""

import logging
import sys

import structlog
from structlog.types import Processor

from app.core.config import Settings
from app.infrastructure.observability.structlog_processors import (
    add_trace_context,
    drop_color_message_key,
)


def configure_logging(settings: Settings) -> None:
    """Configure structlog + stdlib logging to emit correlated structured logs.

    Idempotent: safe to call once at process startup (app lifespan, see
    `app.core.lifespan`).
    """

    shared_processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        drop_color_message_key,
        add_trace_context,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if settings.log_json:
        renderer: Processor = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer()

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers = [handler]
    root_logger.setLevel(settings.log_level)

    for noisy_logger in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(noisy_logger).handlers = [handler]
        logging.getLogger(noisy_logger).propagate = False


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Return a bound structlog logger for the given module name."""

    logger: structlog.stdlib.BoundLogger = structlog.get_logger(name)
    return logger
