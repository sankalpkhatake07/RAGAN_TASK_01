from abc import abstractmethod
from uuid import UUID

from app.domain.ports.repository import RepositoryPort
from app.modules.notifications.domain.entities import NotificationLog


class NotificationLogRepositoryPort(RepositoryPort[NotificationLog]):
    @abstractmethod
    async def list_for_user(self, user_id: UUID, *, limit: int = 20) -> list[NotificationLog]: ...
