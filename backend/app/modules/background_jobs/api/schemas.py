from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.modules.background_jobs.domain.enums import DeadLetterStatus


class DeadLetterEntryResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    task_name: str
    payload: dict[str, Any]
    error_message: str
    retry_count: int
    status: DeadLetterStatus
    replayed_at: datetime | None
    created_at: datetime
