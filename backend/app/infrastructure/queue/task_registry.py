"""Maps a task name to the async handler that executes it.

Foundation-level and backend-agnostic: today's in-process
`BackgroundTasksQueueAdapter` looks up handlers here directly; a future
Celery/RabbitMQ/Arq adapter would instead register the same handler
functions as that backend's own tasks (e.g. `@celery_app.task`) — this
registry is what makes that swap a pure infrastructure-layer change, with
every module registering its own handlers once at composition-root
startup (`app.core.container.build_container`), the same place every
other cross-cutting adapter is wired.
"""

from collections.abc import Awaitable, Callable
from typing import Any

TaskHandler = Callable[[dict[str, Any]], Awaitable[None]]


class TaskRegistry:
    def __init__(self) -> None:
        self._handlers: dict[str, TaskHandler] = {}

    def register(self, task_name: str, handler: TaskHandler) -> None:
        if task_name in self._handlers:
            raise ValueError(f"Task {task_name!r} is already registered")
        self._handlers[task_name] = handler

    def get(self, task_name: str) -> TaskHandler:
        try:
            return self._handlers[task_name]
        except KeyError:
            raise ValueError(f"No handler registered for task {task_name!r}") from None
