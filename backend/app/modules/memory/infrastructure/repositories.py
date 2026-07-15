"""SQLAlchemy repository implementing `MemoryItemRepositoryPort`."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import delete as sa_delete
from sqlalchemy import func, select

from app.infrastructure.db.repository import BaseSQLAlchemyRepository
from app.modules.memory.domain.entities import MemoryItem
from app.modules.memory.domain.enums import MemoryType, TurnRole
from app.modules.memory.domain.ports.repositories import MemoryItemRepositoryPort
from app.modules.memory.infrastructure.models import MemoryItemModel


class MemoryItemRepository(
    BaseSQLAlchemyRepository[MemoryItem, MemoryItemModel], MemoryItemRepositoryPort
):
    model_type = MemoryItemModel

    def _to_entity(self, model: MemoryItemModel) -> MemoryItem:
        return MemoryItem(
            id=model.id,
            conversation_id=model.conversation_id,
            user_id=model.user_id,
            tenant_id=model.tenant_id,
            memory_type=MemoryType(model.memory_type),
            content=model.content,
            role=TurnRole(model.role) if model.role is not None else None,
            sequence_number=model.sequence_number,
            importance_score=model.importance_score,
            vector_ref=model.vector_ref,
            expires_at=model.expires_at,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: MemoryItem) -> MemoryItemModel:
        return MemoryItemModel(
            id=entity.id,
            conversation_id=entity.conversation_id,
            user_id=entity.user_id,
            tenant_id=entity.tenant_id,
            memory_type=entity.memory_type.value,
            content=entity.content,
            role=entity.role.value if entity.role is not None else None,
            sequence_number=entity.sequence_number,
            importance_score=entity.importance_score,
            vector_ref=entity.vector_ref,
            expires_at=entity.expires_at,
        )

    async def list_for_conversation(
        self, conversation_id: UUID, *, memory_type: MemoryType | None = None
    ) -> list[MemoryItem]:
        query = select(MemoryItemModel).where(MemoryItemModel.conversation_id == conversation_id)
        if memory_type is not None:
            query = query.where(MemoryItemModel.memory_type == memory_type.value)
        query = query.order_by(MemoryItemModel.sequence_number)
        result = await self._session.execute(query)
        return [self._to_entity(model) for model in result.scalars().all()]

    async def delete_many(self, ids: list[UUID]) -> None:
        if not ids:
            return
        await self._session.execute(sa_delete(MemoryItemModel).where(MemoryItemModel.id.in_(ids)))
        await self._session.flush()

    async def delete_expired(self, *, before: datetime) -> int:
        result = await self._session.execute(
            sa_delete(MemoryItemModel)
            .where(MemoryItemModel.expires_at.is_not(None))
            .where(MemoryItemModel.expires_at < before)
        )
        await self._session.flush()
        return int(getattr(result, "rowcount", 0) or 0)

    async def count_by_type_since(self, *, since: datetime) -> dict[str, int]:
        result = await self._session.execute(
            select(MemoryItemModel.memory_type, func.count())
            .where(MemoryItemModel.created_at >= since)
            .group_by(MemoryItemModel.memory_type)
        )
        return {memory_type: count for memory_type, count in result.all()}
