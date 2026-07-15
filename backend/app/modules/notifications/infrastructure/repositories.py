from uuid import UUID

from sqlalchemy import select

from app.infrastructure.db.repository import BaseSQLAlchemyRepository
from app.modules.notifications.domain.entities import NotificationLog
from app.modules.notifications.domain.enums import (
    NotificationChannel,
    NotificationEventType,
    NotificationStatus,
)
from app.modules.notifications.domain.ports.repositories import NotificationLogRepositoryPort
from app.modules.notifications.infrastructure.models import NotificationLogModel


class NotificationLogRepository(
    BaseSQLAlchemyRepository[NotificationLog, NotificationLogModel], NotificationLogRepositoryPort
):
    model_type = NotificationLogModel

    def _to_entity(self, model: NotificationLogModel) -> NotificationLog:
        return NotificationLog(
            id=model.id,
            user_id=model.user_id,
            tenant_id=model.tenant_id,
            channel=NotificationChannel(model.channel),
            event_type=NotificationEventType(model.event_type),
            target=model.target,
            payload=dict(model.payload),
            status=NotificationStatus(model.status),
            error_message=model.error_message,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: NotificationLog) -> NotificationLogModel:
        return NotificationLogModel(
            id=entity.id,
            user_id=entity.user_id,
            tenant_id=entity.tenant_id,
            channel=entity.channel.value,
            event_type=entity.event_type.value,
            target=entity.target,
            payload=dict(entity.payload),
            status=entity.status.value,
            error_message=entity.error_message,
        )

    async def list_for_user(self, user_id: UUID, *, limit: int = 20) -> list[NotificationLog]:
        result = await self._session.execute(
            select(NotificationLogModel)
            .where(NotificationLogModel.user_id == user_id)
            .order_by(NotificationLogModel.created_at.desc())
            .limit(limit)
        )
        return [self._to_entity(model) for model in result.scalars().all()]
