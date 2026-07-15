from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from app.modules.background_jobs.domain.enums import DeadLetterStatus


@dataclass(frozen=True, slots=True)
class RecordDeadLetterRequest:
    task_name: str
    payload: dict[str, Any]
    error_message: str
    retry_count: int


@dataclass(frozen=True, slots=True)
class DeadLetterEntrySummary:
    id: UUID
    task_name: str
    payload: dict[str, Any]
    error_message: str
    retry_count: int
    status: DeadLetterStatus
    replayed_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ListDeadLettersRequest:
    limit: int = 20
    offset: int = 0


@dataclass(frozen=True, slots=True)
class ReplayDeadLetterRequest:
    entry_id: UUID
    actor_id: UUID
