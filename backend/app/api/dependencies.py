"""Shared FastAPI `Depends` providers.

Every dependency here resolves state from `request.app.state.container`
(the composition root, `app.core.container`) rather than constructing
anything itself — this is the request-scoped half of dependency injection
described in ARCHITECTURE.md §6.
"""

from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import BackgroundTasks, Depends, Request
from qdrant_client import AsyncQdrantClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.container import Container
from app.domain.ports.queue_port import QueuePort
from app.domain.value_objects import CorrelationId
from app.infrastructure.queue.background_tasks_queue_adapter import BackgroundTasksQueueAdapter
from app.infrastructure.queue.celery_queue_adapter import CeleryQueueAdapter


def get_container(request: Request) -> Container:
    """Return the process-wide composition root attached at startup."""

    return request.app.state.container  # type: ignore[no-any-return]


def get_settings_dependency(container: Annotated[Container, Depends(get_container)]) -> Settings:
    """Return the validated application settings."""

    return container.settings


async def get_db_session(
    container: Annotated[Container, Depends(get_container)],
) -> AsyncGenerator[AsyncSession]:
    """Yield a request-scoped async SQLAlchemy session.

    Per CODING_STANDARDS.md §12, only repository/infrastructure code
    touches the session directly; route handlers pass it through to an
    application service, never querying it themselves.

    IMPORTANT — this session is **not auto-committing**: `async with
    session:` only closes the session on exit, it does not commit pending
    work (SQLAlchemy only auto-commits/rolls-back for `session_factory.
    begin()`, which this is deliberately not, to leave transaction
    boundaries to the caller). Any use case that writes data must either
    call `session.commit()` itself or, preferably, go through
    `app.infrastructure.db.uow.SqlAlchemyUnitOfWork`, which does commit on
    a clean exit and roll back on exception. A repository built directly
    on this dependency that assumes writes persist without an explicit
    commit will silently lose them.
    """

    async with container.db_session_factory() as session:
        yield session


def get_redis(container: Annotated[Container, Depends(get_container)]) -> Redis:
    """Return the process-wide Redis client."""

    return container.redis_client


def get_qdrant(container: Annotated[Container, Depends(get_container)]) -> AsyncQdrantClient:
    """Return the process-wide Qdrant client."""

    return container.qdrant_client


def get_queue_port(
    background_tasks: BackgroundTasks, container: Annotated[Container, Depends(get_container)]
) -> QueuePort:
    """Return the process's `QueuePort` adapter.

    The single seam every module's own `get_queue` provider should
    delegate to (Milestone 13) — `celery_enabled` switches between the
    real `CeleryQueueAdapter` (production, a RabbitMQ-backed worker
    process) and the existing in-process `BackgroundTasksQueueAdapter`
    (local dev / sandboxes without a broker), with zero change to any
    application-layer code on either side, exactly as `QueuePort`'s own
    docstring has promised since Milestone 5.
    """

    if container.settings.celery_enabled:
        return CeleryQueueAdapter()
    return BackgroundTasksQueueAdapter(background_tasks, container.task_registry)


def get_correlation_id(request: Request) -> CorrelationId:
    """Return the correlation ID resolved by `correlation_id_middleware` for this request."""

    return request.state.correlation_id  # type: ignore[no-any-return]
