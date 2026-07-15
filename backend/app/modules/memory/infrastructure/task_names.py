"""Task-name constants for this module's `QueuePort`/Celery-Beat usage —
shared between whoever schedules the task (`celery_app.py`'s
`beat_schedule`) and whoever registers the handler
(`register_memory_task_handlers`), so the string literal exists in
exactly one place.
"""

from typing import Final

EXPIRE_STALE_MEMORY_TASK: Final = "memory.expire_stale"
