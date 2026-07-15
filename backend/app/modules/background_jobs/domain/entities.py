"""Dead Letter Queue domain entities (Milestone 13, Production
Readiness — Background Workers). `API_SPEC.md` §11 has referenced
`/admin/dlq`/`/admin/dlq/{id}/replay` since Milestone 1; no module ever
owned the concept until now — every module's own async pipeline has
instead reached its own terminal `failed`/`degraded` status on its own
job row (OCR/chunking/embedding jobs, `README.md`'s Milestone 4
self-review calls this "this milestone's own Dead Letter Queue"). This
module is the **platform-wide** DLQ: entries a Celery task handler
writes here after exhausting its own bounded retries, independent of
which specific job-shaped aggregate (if any) it was working on.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from app.domain.base_entity import AggregateRoot
from app.modules.background_jobs.domain.enums import DeadLetterStatus
from app.modules.background_jobs.domain.exceptions import DeadLetterEntryAlreadyReplayedError
from app.shared.utils.datetime_utils import utc_now


@dataclass(kw_only=True)
class DeadLetterEntry(AggregateRoot):
    task_name: str
    payload: dict[str, Any] = field(default_factory=dict)
    error_message: str
    retry_count: int
    status: DeadLetterStatus = DeadLetterStatus.PENDING
    replayed_at: datetime | None = None
    replayed_by: UUID | None = None

    def mark_replayed(self, *, actor_id: UUID) -> None:
        if self.status is DeadLetterStatus.REPLAYED:
            raise DeadLetterEntryAlreadyReplayedError(
                f"Dead letter entry {self.id} was already replayed"
            )
        self.status = DeadLetterStatus.REPLAYED
        self.replayed_by = actor_id
        self.replayed_at = utc_now()
        self.touch()
