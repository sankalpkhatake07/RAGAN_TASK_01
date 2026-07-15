"""Curriculum Management use cases: Create/Update/Delete/List for
Subject/Chapter/Topic nodes, plus Content Approval's read side (listing
negatively-rated question feedback for admin review) lives in
`content_approval_use_cases.py` alongside this file.
"""

from app.application.use_case import UseCase
from app.modules.curriculum.application.dtos import (
    CreateNodeRequest,
    CurriculumNodeSummary,
    DeleteNodeRequest,
    ListChildrenRequest,
    UpdateNodeRequest,
)
from app.modules.curriculum.application.mapping import to_node_summary
from app.modules.curriculum.domain.entities import CurriculumNode
from app.modules.curriculum.domain.exceptions import (
    CurriculumNodeInUseError,
    CurriculumNodeNotFoundError,
)
from app.modules.curriculum.infrastructure.unit_of_work import CurriculumUnitOfWork


class CreateNodeUseCase(UseCase[CreateNodeRequest, CurriculumNodeSummary]):
    def __init__(self, uow: CurriculumUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: CreateNodeRequest) -> CurriculumNodeSummary:
        async with self._uow:
            parent = (
                await self._uow.nodes.get_by_id(request.parent_id)
                if request.parent_id is not None
                else None
            )
            node = CurriculumNode(
                tenant_id=request.tenant_id,
                node_type=request.node_type,
                parent_id=request.parent_id,
                name=request.name,
                description=request.description,
                order_index=request.order_index,
                created_by=request.actor_id,
            )
            node.validate_parent_type(parent.node_type if parent else None)
            await self._uow.nodes.add(node)
            await self._uow.commit()
            return to_node_summary(node)


class UpdateNodeUseCase(UseCase[UpdateNodeRequest, CurriculumNodeSummary]):
    def __init__(self, uow: CurriculumUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: UpdateNodeRequest) -> CurriculumNodeSummary:
        async with self._uow:
            node = await self._uow.nodes.get_by_id(request.node_id)
            if node is None or node.tenant_id != request.tenant_id:
                raise CurriculumNodeNotFoundError(f"Curriculum node {request.node_id} not found")
            node.update(
                name=request.name, description=request.description, order_index=request.order_index
            )
            await self._uow.nodes.save(node)
            await self._uow.commit()
            return to_node_summary(node)


class DeleteNodeUseCase(UseCase[DeleteNodeRequest, None]):
    def __init__(self, uow: CurriculumUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: DeleteNodeRequest) -> None:
        async with self._uow:
            node = await self._uow.nodes.get_by_id(request.node_id)
            if node is None or node.tenant_id != request.tenant_id:
                raise CurriculumNodeNotFoundError(f"Curriculum node {request.node_id} not found")
            child_count = await self._uow.nodes.count_children(node.id)
            if child_count > 0:
                raise CurriculumNodeInUseError(
                    f"Curriculum node {node.id} has {child_count} child node(s) "
                    "and cannot be deleted"
                )
            await self._uow.nodes.delete(node.id)
            await self._uow.commit()


class ListChildrenUseCase(UseCase[ListChildrenRequest, list[CurriculumNodeSummary]]):
    def __init__(self, uow: CurriculumUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: ListChildrenRequest) -> list[CurriculumNodeSummary]:
        async with self._uow:
            nodes = await self._uow.nodes.list_children(
                request.parent_id, tenant_id=request.tenant_id, node_type=request.node_type
            )
            return [to_node_summary(n) for n in nodes]
