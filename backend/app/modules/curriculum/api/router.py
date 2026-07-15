"""Curriculum Management API — Subject/Chapter/Topic Management as one
hierarchical resource (`API_SPEC.md` §5, Milestone 12)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.schemas.envelope import ResponseEnvelope, ResponseMeta
from app.domain.value_objects import CorrelationId
from app.modules.curriculum.api.dependencies import (
    get_create_node_use_case,
    get_delete_node_use_case,
    get_list_children_use_case,
    get_update_node_use_case,
)
from app.modules.curriculum.api.schemas import (
    CreateNodeRequestSchema,
    CurriculumNodeResponseSchema,
    UpdateNodeRequestSchema,
)
from app.modules.curriculum.application.dtos import (
    CreateNodeRequest,
    CurriculumNodeSummary,
    DeleteNodeRequest,
    ListChildrenRequest,
    UpdateNodeRequest,
)
from app.modules.curriculum.application.use_cases.node_use_cases import (
    CreateNodeUseCase,
    DeleteNodeUseCase,
    ListChildrenUseCase,
    UpdateNodeUseCase,
)
from app.modules.curriculum.domain.enums import CurriculumNodeType
from app.modules.identity.api.dependencies import require_permission
from app.modules.identity.domain.ports.security import AccessTokenClaims
from app.modules.identity.domain.services.permissions import Permission

router = APIRouter(prefix="/admin/curriculum", tags=["curriculum-admin"])

_ManagerPrincipalDep = Annotated[
    AccessTokenClaims, Depends(require_permission(Permission.CURRICULUM_MANAGE))
]


def _meta() -> ResponseMeta:
    correlation_id = CorrelationId.new()
    return ResponseMeta(correlation_id=str(correlation_id), request_id=str(correlation_id))


def _to_schema(summary: CurriculumNodeSummary) -> CurriculumNodeResponseSchema:
    return CurriculumNodeResponseSchema(
        id=summary.id,
        node_type=summary.node_type.value,
        parent_id=summary.parent_id,
        name=summary.name,
        description=summary.description,
        order_index=summary.order_index,
        created_at=summary.created_at,
    )


@router.post(
    "/nodes",
    response_model=ResponseEnvelope[CurriculumNodeResponseSchema],
    status_code=status.HTTP_201_CREATED,
)
async def create_node(
    body: CreateNodeRequestSchema,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[CreateNodeUseCase, Depends(get_create_node_use_case)],
) -> ResponseEnvelope[CurriculumNodeResponseSchema]:
    result = await use_case.execute(
        CreateNodeRequest(
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            node_type=CurriculumNodeType(body.node_type),
            parent_id=body.parent_id,
            name=body.name,
            description=body.description,
            order_index=body.order_index,
        )
    )
    return ResponseEnvelope(data=_to_schema(result), meta=_meta())


@router.put("/nodes/{node_id}", response_model=ResponseEnvelope[CurriculumNodeResponseSchema])
async def update_node(
    node_id: UUID,
    body: UpdateNodeRequestSchema,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[UpdateNodeUseCase, Depends(get_update_node_use_case)],
) -> ResponseEnvelope[CurriculumNodeResponseSchema]:
    result = await use_case.execute(
        UpdateNodeRequest(
            node_id=node_id,
            tenant_id=principal.tenant_id,
            name=body.name,
            description=body.description,
            order_index=body.order_index,
        )
    )
    return ResponseEnvelope(data=_to_schema(result), meta=_meta())


@router.delete("/nodes/{node_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_node(
    node_id: UUID,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[DeleteNodeUseCase, Depends(get_delete_node_use_case)],
) -> None:
    await use_case.execute(DeleteNodeRequest(node_id=node_id, tenant_id=principal.tenant_id))


@router.get("/nodes", response_model=ResponseEnvelope[list[CurriculumNodeResponseSchema]])
async def list_nodes(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[ListChildrenUseCase, Depends(get_list_children_use_case)],
    parent_id: UUID | None = None,
    node_type: str | None = None,
) -> ResponseEnvelope[list[CurriculumNodeResponseSchema]]:
    results = await use_case.execute(
        ListChildrenRequest(
            tenant_id=principal.tenant_id,
            parent_id=parent_id,
            node_type=CurriculumNodeType(node_type) if node_type else None,
        )
    )
    return ResponseEnvelope(data=[_to_schema(r) for r in results], meta=_meta())
