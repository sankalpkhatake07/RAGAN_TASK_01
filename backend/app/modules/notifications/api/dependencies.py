from typing import Annotated

from fastapi import Depends

from app.api.dependencies import get_container
from app.core.container import Container
from app.modules.notifications.application.use_cases.list_notifications_use_case import (
    ListNotificationsUseCase,
)
from app.modules.notifications.application.use_cases.send_notification_use_case import (
    SendNotificationUseCase,
)
from app.modules.notifications.infrastructure.unit_of_work import NotificationsUnitOfWork

ContainerDep = Annotated[Container, Depends(get_container)]


def get_notifications_uow(container: ContainerDep) -> NotificationsUnitOfWork:
    return NotificationsUnitOfWork(container.db_session_factory)


NotificationsUowDep = Annotated[NotificationsUnitOfWork, Depends(get_notifications_uow)]


def get_send_notification_use_case(
    uow: NotificationsUowDep, container: ContainerDep
) -> SendNotificationUseCase:
    return SendNotificationUseCase(uow, container.email_notifier, container.webhook_notifier)


def get_list_notifications_use_case(uow: NotificationsUowDep) -> ListNotificationsUseCase:
    return ListNotificationsUseCase(uow)
