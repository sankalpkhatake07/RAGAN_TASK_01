"""The one generic Celery task every module's registered handler flows
through — mirrors `BackgroundTasksQueueAdapter._run`'s identical
"look the handler up in `TaskRegistry`, run it" shape, with two real
additions a production worker needs and the in-process adapter doesn't:
bounded retry (the generic, foundation-level `RetryEngine`) and a
Dead Letter Queue write on final exhaustion.

A worker process built once per process (`asyncio.run`-driven, since
Celery's own task execution model is synchronous) — the exact same
`build_container` composition root the API process uses, so every
module's handler runs against identically-wired dependencies whether
it's the in-process adapter or a real worker picking it up.
"""

import asyncio
from typing import Any

from app.core.config import get_settings
from app.core.container import Container, build_container
from app.core.logging import get_logger
from app.infrastructure.queue.celery_app import celery_app
from app.infrastructure.resilience.retry_engine import RetryEngine, RetryExhaustedError
from app.modules.background_jobs.application.dtos import RecordDeadLetterRequest
from app.modules.background_jobs.application.use_cases.dead_letter_use_cases import (
    RecordDeadLetterUseCase,
)
from app.modules.background_jobs.infrastructure.unit_of_work import BackgroundJobsUnitOfWork

logger = get_logger(__name__)

_container: Container | None = None


async def _get_container() -> Container:
    global _container
    if _container is None:
        _container = await build_container(get_settings())
    return _container


async def _execute(task_name: str, payload: dict[str, Any]) -> None:
    container = await _get_container()
    settings = container.settings
    handler = container.task_registry.get(task_name)

    retry_engine = RetryEngine(
        max_retries=settings.celery_task_max_retries,
        backoff_base_seconds=settings.celery_task_retry_backoff_seconds,
    )

    try:
        await retry_engine.call_with_retry(task_name, lambda: handler(payload))
    except RetryExhaustedError as exc:
        logger.error(
            "celery_task_exhausted_retries",
            task_name=task_name,
            attempts=exc.attempts,
            error=str(exc.last_error),
        )
        dlq_uow = BackgroundJobsUnitOfWork(container.db_session_factory)
        await RecordDeadLetterUseCase(dlq_uow).execute(
            RecordDeadLetterRequest(
                task_name=task_name,
                payload=payload,
                error_message=str(exc.last_error),
                retry_count=exc.attempts,
            )
        )


def _run_registered_task(task_name: str, payload: dict[str, Any]) -> None:
    asyncio.run(_execute(task_name, payload))


# `celery_app.task(...)` resolves to `Any` under `ignore_missing_imports`
# (celery ships no stubs), so the call below is untyped but requires no
# explicit suppression — assigning through a plain function (rather than
# the `@decorator` form) avoids mypy's separate `untyped-decorator` check.
run_registered_task = celery_app.task(
    name="app.infrastructure.queue.celery_task_runner.run_registered_task"
)(_run_registered_task)
