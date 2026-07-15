"""Notifications domain entities — Email + Webhook (Milestone 12,
Notifications). `NotificationLog` is a real, persisted delivery record
(audit trail of what was sent, to whom, and whether it succeeded) —
not a fire-and-forget side effect with no evidence it happened.
"""

from dataclasses import dataclass, field
from uuid import UUID

from app.domain.base_entity import AggregateRoot
from app.modules.notifications.domain.enums import (
    NotificationChannel,
    NotificationEventType,
    NotificationStatus,
)


@dataclass(kw_only=True)
class NotificationLog(AggregateRoot):
    user_id: UUID
    tenant_id: UUID | None = None
    channel: NotificationChannel
    event_type: NotificationEventType
    target: str
    """Email address for `EMAIL`, URL for `WEBHOOK`."""
    payload: dict[str, object] = field(default_factory=dict)
    status: NotificationStatus = NotificationStatus.SENT
    error_message: str | None = None

    def mark_failed(self, *, error_message: str) -> None:
        self.status = NotificationStatus.FAILED
        self.error_message = error_message
        self.touch()
