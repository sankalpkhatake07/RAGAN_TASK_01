"""The Celery application instance — RabbitMQ broker, Redis result
backend (Milestone 13, Background Workers). A real worker process runs
`celery -A app.infrastructure.queue.celery_app worker` against this
instance; `celery_task_runner.run_registered_task` is the one generic
task every module's registered handler flows through, mirroring
`BackgroundTasksQueueAdapter`'s identical "look the handler up in
`TaskRegistry`, run it" shape — the only thing that changes between
adapters is *how* the work gets to a worker, never how it's dispatched
to the right handler.
"""

from celery import Celery

from app.core.config import get_settings
from app.modules.memory.infrastructure.task_names import EXPIRE_STALE_MEMORY_TASK

settings = get_settings()

celery_app = Celery(
    "study_matrix",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    # Scheduler (Celery Beat) — periodic maintenance tasks. Each entry
    # names a task already registered in `TaskRegistry` at composition-
    # root startup; Beat dispatches through the identical `run_
    # registered_task` path a one-off `enqueue()` call uses.
    beat_schedule={
        "expire-stale-memory-hourly": {
            "task": "app.infrastructure.queue.celery_task_runner.run_registered_task",
            "schedule": 3600.0,
            "args": (EXPIRE_STALE_MEMORY_TASK, {}),
        },
    },
)
