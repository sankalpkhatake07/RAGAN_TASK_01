from uuid import uuid4

from app.modules.notifications.application.dtos import SendNotificationRequest
from app.modules.notifications.application.use_cases.send_notification_use_case import (
    SendNotificationUseCase,
)
from app.modules.notifications.domain.enums import (
    NotificationChannel,
    NotificationEventType,
    NotificationStatus,
)
from tests.unit.modules.notifications.application.fakes import (
    FakeEmailNotifier,
    FakeNotificationsUnitOfWork,
    FakeWebhookNotifier,
)


async def test_send_email_notification_persists_sent_log() -> None:
    uow = FakeNotificationsUnitOfWork()
    email = FakeEmailNotifier()
    webhook = FakeWebhookNotifier()

    result = await SendNotificationUseCase(uow, email, webhook).execute(
        SendNotificationRequest(
            user_id=uuid4(),
            tenant_id=None,
            channel=NotificationChannel.EMAIL,
            event_type=NotificationEventType.QUESTION_ANSWERED,
            target="student@example.com",
            subject="Your question was answered",
            body="Here is your answer.",
        )
    )

    assert result.status is NotificationStatus.SENT
    assert len(email.calls) == 1
    assert len(webhook.calls) == 0


async def test_send_webhook_notification_persists_sent_log() -> None:
    uow = FakeNotificationsUnitOfWork()
    email = FakeEmailNotifier()
    webhook = FakeWebhookNotifier()

    result = await SendNotificationUseCase(uow, email, webhook).execute(
        SendNotificationRequest(
            user_id=uuid4(),
            tenant_id=None,
            channel=NotificationChannel.WEBHOOK,
            event_type=NotificationEventType.DOCUMENT_READY,
            target="https://example.com/hook",
            payload={"document_id": "abc"},
        )
    )

    assert result.status is NotificationStatus.SENT
    assert len(webhook.calls) == 1
    assert webhook.calls[0]["payload"] == {"document_id": "abc"}


async def test_failed_webhook_delivery_is_recorded_not_dropped() -> None:
    uow = FakeNotificationsUnitOfWork()
    email = FakeEmailNotifier()
    webhook = FakeWebhookNotifier(should_fail=True)

    result = await SendNotificationUseCase(uow, email, webhook).execute(
        SendNotificationRequest(
            user_id=uuid4(),
            tenant_id=None,
            channel=NotificationChannel.WEBHOOK,
            event_type=NotificationEventType.CONTENT_FLAGGED,
            target="https://example.com/hook",
        )
    )

    assert result.status is NotificationStatus.FAILED
    assert result.error_message is not None
    assert len(uow.logs.by_id) == 1
