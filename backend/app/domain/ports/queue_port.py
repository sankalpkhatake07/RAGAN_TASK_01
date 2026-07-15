"""Abstract async task queue port.

Per Milestone 5's explicit architectural requirement: application-layer
use cases depend only on `enqueue(task_name, payload)` — never on how a
task is physically dispatched or picked up. Today's concrete adapter
(`app.infrastructure.queue.background_tasks_queue_adapter.
BackgroundTasksQueueAdapter`) wraps Starlette `BackgroundTasks`; a future
Celery/RabbitMQ/Arq-backed adapter is a new class implementing this same
port, with the exact same `enqueue()` call sites in every use case —
zero application-layer changes required to swap backends.

`payload` must be JSON-serializable: real message-queue backends
serialize it over the wire even though today's in-process adapter
doesn't strictly need to — callers must not rely on being able to pass
non-serializable objects.
"""

from abc import ABC, abstractmethod
from typing import Any


class QueuePort(ABC):
    @abstractmethod
    async def enqueue(self, task_name: str, payload: dict[str, Any]) -> None:
        """Schedule `task_name` for asynchronous execution with `payload`.

        Returns immediately — execution happens out of band. `task_name`
        must have a handler registered (see `TaskRegistry`) with whichever
        adapter/worker ultimately picks it up.
        """
