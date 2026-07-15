from app.application.use_case import UseCase
from app.modules.notifications.application.dtos import (
    ListNotificationsRequest,
    NotificationLogSummary,
)
from app.modules.notifications.application.use_cases.send_notification_use_case import _to_summary
from app.modules.notifications.infrastructure.unit_of_work import NotificationsUnitOfWork


class ListNotificationsUseCase(UseCase[ListNotificationsRequest, list[NotificationLogSummary]]):
    def __init__(self, uow: NotificationsUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: ListNotificationsRequest) -> list[NotificationLogSummary]:
        async with self._uow:
            logs = await self._uow.logs.list_for_user(request.user_id, limit=request.limit)
            return [_to_summary(log) for log in logs]
