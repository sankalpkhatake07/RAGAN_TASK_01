from app.infrastructure.db.uow import SqlAlchemyUnitOfWork
from app.modules.notifications.infrastructure.repositories import NotificationLogRepository


class NotificationsUnitOfWork(SqlAlchemyUnitOfWork):
    @property
    def logs(self) -> NotificationLogRepository:
        return NotificationLogRepository(self.session)
