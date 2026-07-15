"""In-memory fakes for Notifications application-layer unit tests."""

from types import TracebackType
from uuid import UUID

from app.modules.notifications.domain.entities import NotificationLog
from app.modules.notifications.domain.exceptions import NotificationDeliveryError
from app.modules.notifications.domain.ports.sender import EmailNotifierPort, WebhookNotifierPort


class FakeNotificationLogRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, NotificationLog] = {}

    async def get_by_id(self, entity_id: UUID) -> NotificationLog | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: NotificationLog) -> NotificationLog:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def list_for_user(self, user_id: UUID, *, limit: int = 20) -> list[NotificationLog]:
        results = [log for log in self.by_id.values() if log.user_id == user_id]
        results.sort(key=lambda log: log.created_at, reverse=True)
        return results[:limit]


class FakeNotificationsUnitOfWork:
    def __init__(self) -> None:
        self.logs = FakeNotificationLogRepository()

    async def __aenter__(self) -> "FakeNotificationsUnitOfWork":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    async def commit(self) -> None:
        pass

    async def rollback(self) -> None:
        pass


class FakeEmailNotifier(EmailNotifierPort):
    def __init__(self, *, should_fail: bool = False) -> None:
        self.should_fail = should_fail
        self.calls: list[dict[str, str]] = []

    async def send(self, *, to: str, subject: str, body: str) -> None:
        self.calls.append({"to": to, "subject": subject, "body": body})
        if self.should_fail:
            raise NotificationDeliveryError("simulated email failure")


class FakeWebhookNotifier(WebhookNotifierPort):
    def __init__(self, *, should_fail: bool = False) -> None:
        self.should_fail = should_fail
        self.calls: list[dict[str, object]] = []

    async def send(self, *, url: str, payload: dict[str, object]) -> None:
        self.calls.append({"url": url, "payload": payload})
        if self.should_fail:
            raise NotificationDeliveryError("simulated webhook failure")
