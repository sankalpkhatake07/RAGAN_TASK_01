from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class NotificationLogResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    channel: str
    event_type: str
    target: str
    status: str
    error_message: str | None
    created_at: datetime
