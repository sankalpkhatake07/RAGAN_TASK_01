from sqlalchemy import select

from app.infrastructure.db.repository import BaseSQLAlchemyRepository
from app.modules.background_jobs.domain.entities import DeadLetterEntry
from app.modules.background_jobs.domain.enums import DeadLetterStatus
from app.modules.background_jobs.domain.ports.repositories import DeadLetterEntryRepositoryPort
from app.modules.background_jobs.infrastructure.models import DeadLetterEntryModel


class DeadLetterEntryRepository(
    BaseSQLAlchemyRepository[DeadLetterEntry, DeadLetterEntryModel], DeadLetterEntryRepositoryPort
):
    model_type = DeadLetterEntryModel

    def _to_entity(self, model: DeadLetterEntryModel) -> DeadLetterEntry:
        return DeadLetterEntry(
            id=model.id,
            task_name=model.task_name,
            payload=dict(model.payload),
            error_message=model.error_message,
            retry_count=model.retry_count,
            status=DeadLetterStatus(model.status),
            replayed_at=model.replayed_at,
            replayed_by=model.replayed_by,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: DeadLetterEntry) -> DeadLetterEntryModel:
        return DeadLetterEntryModel(
            id=entity.id,
            task_name=entity.task_name,
            payload=dict(entity.payload),
            error_message=entity.error_message,
            retry_count=entity.retry_count,
            status=entity.status.value,
            replayed_at=entity.replayed_at,
            replayed_by=entity.replayed_by,
        )

    async def save(self, entity: DeadLetterEntry) -> None:
        model = await self._session.get(DeadLetterEntryModel, entity.id)
        if model is None:
            return
        model.status = entity.status.value
        model.replayed_at = entity.replayed_at
        model.replayed_by = entity.replayed_by
        await self._session.flush()

    async def list_all(self, *, limit: int = 20, offset: int = 0) -> list[DeadLetterEntry]:
        result = await self._session.execute(
            select(DeadLetterEntryModel)
            .order_by(DeadLetterEntryModel.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return [self._to_entity(model) for model in result.scalars().all()]
