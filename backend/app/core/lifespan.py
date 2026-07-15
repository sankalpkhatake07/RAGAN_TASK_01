"""FastAPI application lifespan: startup and shutdown of infrastructure.

Per ARCHITECTURE.md §6, this is the one place infrastructure adapters are
constructed and torn down for the whole process — routers and services
never construct their own DB engine, Redis client, or Qdrant client.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import Settings, get_settings
from app.core.container import build_container
from app.core.logging import configure_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Build the composition root on startup; release it on shutdown."""

    settings: Settings = get_settings()
    configure_logging(settings)

    logger.info(
        "application_starting",
        app_name=settings.app_name,
        app_version=settings.app_version,
        environment=settings.app_env.value,
    )

    container = await build_container(settings)
    app.state.container = container

    logger.info("application_started")
    try:
        yield
    finally:
        logger.info("application_stopping")
        await container.close()
        logger.info("application_stopped")
