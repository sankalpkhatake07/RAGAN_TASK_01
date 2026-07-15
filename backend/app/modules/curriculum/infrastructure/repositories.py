from uuid import UUID

from sqlalchemy import func, select

from app.infrastructure.db.repository import BaseSQLAlchemyRepository
from app.modules.curriculum.domain.entities import CurriculumNode
from app.modules.curriculum.domain.enums import CurriculumNodeType
from app.modules.curriculum.domain.ports.repositories import CurriculumNodeRepositoryPort
from app.modules.curriculum.infrastructure.models import CurriculumNodeModel


class CurriculumNodeRepository(
    BaseSQLAlchemyRepository[CurriculumNode, CurriculumNodeModel], CurriculumNodeRepositoryPort
):
    model_type = CurriculumNodeModel

    def _to_entity(self, model: CurriculumNodeModel) -> CurriculumNode:
        return CurriculumNode(
            id=model.id,
            tenant_id=model.tenant_id,
            node_type=CurriculumNodeType(model.node_type),
            parent_id=model.parent_id,
            name=model.name,
            description=model.description,
            order_index=model.order_index,
            created_by=model.created_by,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: CurriculumNode) -> CurriculumNodeModel:
        return CurriculumNodeModel(
            id=entity.id,
            tenant_id=entity.tenant_id,
            node_type=entity.node_type.value,
            parent_id=entity.parent_id,
            name=entity.name,
            description=entity.description,
            order_index=entity.order_index,
            created_by=entity.created_by,
        )

    async def save(self, entity: CurriculumNode) -> None:
        model = await self._session.get(CurriculumNodeModel, entity.id)
        if model is None:
            return
        model.name = entity.name
        model.description = entity.description
        model.order_index = entity.order_index
        await self._session.flush()

    async def list_children(
        self,
        parent_id: UUID | None,
        *,
        tenant_id: UUID | None,
        node_type: CurriculumNodeType | None = None,
    ) -> list[CurriculumNode]:
        query = select(CurriculumNodeModel).where(
            CurriculumNodeModel.parent_id == parent_id, CurriculumNodeModel.tenant_id == tenant_id
        )
        if node_type is not None:
            query = query.where(CurriculumNodeModel.node_type == node_type.value)
        query = query.order_by(CurriculumNodeModel.order_index, CurriculumNodeModel.name)
        result = await self._session.execute(query)
        return [self._to_entity(model) for model in result.scalars().all()]

    async def count_children(self, parent_id: UUID) -> int:
        result = await self._session.execute(
            select(func.count())
            .select_from(CurriculumNodeModel)
            .where(CurriculumNodeModel.parent_id == parent_id)
        )
        return int(result.scalar_one())
