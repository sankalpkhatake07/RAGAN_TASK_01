from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from app.modules.notifications.domain.enums import (
    NotificationChannel,
    NotificationEventType,
    NotificationStatus,
)


@dataclass(frozen=True, slots=True)
class SendNotificationRequest:
    user_id: UUID
    tenant_id: UUID | None
    channel: NotificationChannel
    event_type: NotificationEventType
    target: str
    subject: str = ""
    body: str = ""
    payload: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class NotificationLogSummary:
    id: UUID
    channel: NotificationChannel
    event_type: NotificationEventType
    target: str
    status: NotificationStatus
    error_message: str | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ListNotificationsRequest:
    user_id: UUID
    limit: int = 20
