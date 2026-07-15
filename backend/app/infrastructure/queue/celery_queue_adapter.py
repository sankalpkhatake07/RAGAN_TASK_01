"""A real, RabbitMQ-backed `QueuePort` adapter — Milestone 13's actual
Background Workers deliverable. `enqueue()` dispatches through the one
generic `run_registered_task` Celery task (`celery_task_runner.py`);
every module's own `enqueue(task_name, payload)` call site is unchanged
from `BackgroundTasksQueueAdapter` — exactly the zero-application-layer-
change swap `QueuePort`'s own docstring has promised since Milestone 5.
"""

from typing import Any

from app.domain.ports.queue_port import QueuePort
from app.infrastructure.queue.celery_task_runner import run_registered_task


class CeleryQueueAdapter(QueuePort):
    async def enqueue(self, task_name: str, payload: dict[str, Any]) -> None:
        run_registered_task.delay(task_name, payload)
