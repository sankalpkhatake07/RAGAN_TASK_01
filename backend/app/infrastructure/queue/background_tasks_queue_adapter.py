"""In-process `QueuePort` adapter — today's concrete implementation,
backed by Starlette `BackgroundTasks` (request-scoped, real, not a stub;
the same mechanism `app.modules.ocr`'s own background processor uses).

Construction is necessarily per-request (`BackgroundTasks` is bound to
one response cycle) — see each module's `api/dependencies.py` for the
`Depends`-based construction, mirroring `app.modules.ocr.api.
dependencies.get_processing_queue`'s established pattern.
"""

from typing import Any

from fastapi import BackgroundTasks

from app.core.logging import get_logger
from app.domain.ports.queue_port import QueuePort
from app.infrastructure.queue.task_registry import TaskHandler, TaskRegistry

logger = get_logger(__name__)


class BackgroundTasksQueueAdapter(QueuePort):
    def __init__(self, background_tasks: BackgroundTasks, registry: TaskRegistry) -> None:
        self._background_tasks = background_tasks
        self._registry = registry

    async def enqueue(self, task_name: str, payload: dict[str, Any]) -> None:
        handler = self._registry.get(task_name)
        self._background_tasks.add_task(self._run, task_name, handler, payload)

    async def _run(self, task_name: str, handler: TaskHandler, payload: dict[str, Any]) -> None:
        try:
            await handler(payload)
        except Exception:  # noqa: BLE001
            # Last-resort guard: individual task handlers are expected to
            # catch and record their own failures against whatever job
            # row they own; this only fires for something that broke
            # before/outside that handling.
            logger.error("queue_task_crashed", task_name=task_name, exc_info=True)
