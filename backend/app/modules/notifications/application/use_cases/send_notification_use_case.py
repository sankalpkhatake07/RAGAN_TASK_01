"""`SendNotificationUseCase` — dispatches via the requested channel and
always persists a `NotificationLog` row, whether delivery succeeded or
failed (a failed webhook is recorded, not silently dropped — the same
"record, don't silently drop" discipline `answer_generation`'s
guardrails and `SECURITY.md`'s safety-queue design already established
in this codebase).
"""

from app.application.use_case import UseCase
from app.modules.notifications.application.dtos import (
    NotificationLogSummary,
    SendNotificationRequest,
)
from app.modules.notifications.domain.entities import NotificationLog
from app.modules.notifications.domain.enums import NotificationChannel
from app.modules.notifications.domain.exceptions import NotificationDeliveryError
from app.modules.notifications.domain.ports.sender import EmailNotifierPort, WebhookNotifierPort
from app.modules.notifications.infrastructure.unit_of_work import NotificationsUnitOfWork


def _to_summary(log: NotificationLog) -> NotificationLogSummary:
    return NotificationLogSummary(
        id=log.id,
        channel=log.channel,
        event_type=log.event_type,
        target=log.target,
        status=log.status,
        error_message=log.error_message,
        created_at=log.created_at,
    )


class SendNotificationUseCase(UseCase[SendNotificationRequest, NotificationLogSummary]):
    def __init__(
        self,
        uow: NotificationsUnitOfWork,
        email_notifier: EmailNotifierPort,
        webhook_notifier: WebhookNotifierPort,
    ) -> None:
        self._uow = uow
        self._email_notifier = email_notifier
        self._webhook_notifier = webhook_notifier

    async def execute(self, request: SendNotificationRequest) -> NotificationLogSummary:
        log = NotificationLog(
            user_id=request.user_id,
            tenant_id=request.tenant_id,
            channel=request.channel,
            event_type=request.event_type,
            target=request.target,
            payload=request.payload,
        )

        try:
            if request.channel is NotificationChannel.EMAIL:
                await self._email_notifier.send(
                    to=request.target, subject=request.subject, body=request.body
                )
            else:
                await self._webhook_notifier.send(url=request.target, payload=request.payload)
        except NotificationDeliveryError as exc:
            log.mark_failed(error_message=str(exc))

        async with self._uow:
            await self._uow.logs.add(log)
            await self._uow.commit()

        return _to_summary(log)
