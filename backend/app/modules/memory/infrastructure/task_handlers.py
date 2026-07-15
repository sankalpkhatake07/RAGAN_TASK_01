"""Registers this module's `QueuePort`/Celery-Beat task handlers against
the composition root's `TaskRegistry` (`app.core.container.
build_container`). `EXPIRE_STALE_MEMORY_TASK` is the target of
`celery_app.py`'s hourly `beat_schedule` entry (Milestone 13) — the
Scheduler requirement `ExpireStaleMemoryUseCase`'s own docstring had
flagged as "not yet wired" since Milestone 11.
"""

from typing import TYPE_CHECKING, Any

from app.core.logging import get_logger
from app.modules.memory.application.use_cases.memory_use_cases import ExpireStaleMemoryUseCase
from app.modules.memory.infrastructure.task_names import EXPIRE_STALE_MEMORY_TASK
from app.modules.memory.infrastructure.unit_of_work import MemoryUnitOfWork

if TYPE_CHECKING:
    from app.core.container import Container

logger = get_logger(__name__)


def register_memory_task_handlers(container: "Container") -> None:
    async def _handle_expire_stale_memory(payload: dict[str, Any]) -> None:
        use_case = ExpireStaleMemoryUseCase(MemoryUnitOfWork(container.db_session_factory))
        try:
            removed = await use_case.execute(None)
            logger.info("memory_expire_stale_completed", removed_count=removed)
        except Exception:  # noqa: BLE001
            # Last-resort guard: a scheduled maintenance sweep must never
            # crash the worker process it runs in; the retrying
            # `RetryEngine` in `celery_task_runner` handles transient
            # failures, this only fires for something unretryable.
            logger.error("memory_expire_stale_task_crashed", exc_info=True)

    container.task_registry.register(EXPIRE_STALE_MEMORY_TASK, _handle_expire_stale_memory)
