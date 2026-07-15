"""Generic async SQLAlchemy repository implementing `RepositoryPort`.

Concrete repositories (added by future business modules, e.g. a
`QuestionRepository`) subclass this, provide their ORM model type and the
two mapping methods, and then add domain-meaningful query methods on top
(CODING_STANDARDS.md §14) — this base class only supplies the primitive
get/add/delete mechanics shared by every aggregate.
"""

from abc import abstractmethod
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.base_entity import BaseEntity
from app.domain.ports.repository import RepositoryPort
from app.infrastructure.db.base import Base


class BaseSQLAlchemyRepository[EntityT: BaseEntity, ModelT: Base](RepositoryPort[EntityT]):
    """Primitive persistence operations backed by an async SQLAlchemy session."""

    model_type: type[ModelT]

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @abstractmethod
    def _to_entity(self, model: ModelT) -> EntityT:
        """Map a persisted ORM row to its domain entity."""

    @abstractmethod
    def _to_model(self, entity: EntityT) -> ModelT:
        """Map a domain entity to its ORM row representation."""

    async def get_by_id(self, entity_id: UUID) -> EntityT | None:
        model = await self._session.get(self.model_type, entity_id)
        if model is None:
            return None
        return self._to_entity(model)

    async def add(self, entity: EntityT) -> EntityT:
        model = self._to_model(entity)
        self._session.add(model)
        await self._session.flush()
        return self._to_entity(model)

    async def delete(self, entity_id: UUID) -> None:
        model = await self._session.get(self.model_type, entity_id)
        if model is not None:
            await self._session.delete(model)
            await self._session.flush()

    async def _list_all(self) -> list[EntityT]:
        """Return every row for this model.

        Deliberately underscored/private: a real aggregate repository
        exposes a filtered, domain-meaningful listing method instead of an
        unbounded table scan; this exists only as a building block those
        methods can compose with `select(...)`.
        """

        result = await self._session.execute(select(self.model_type))
        return [self._to_entity(model) for model in result.scalars().all()]
