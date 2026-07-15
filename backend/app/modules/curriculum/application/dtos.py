from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.modules.curriculum.domain.enums import CurriculumNodeType


@dataclass(frozen=True, slots=True)
class CreateNodeRequest:
    actor_id: UUID
    tenant_id: UUID | None
    node_type: CurriculumNodeType
    parent_id: UUID | None
    name: str
    description: str | None = None
    order_index: int = 0


@dataclass(frozen=True, slots=True)
class UpdateNodeRequest:
    node_id: UUID
    tenant_id: UUID | None
    name: str
    description: str | None
    order_index: int


@dataclass(frozen=True, slots=True)
class DeleteNodeRequest:
    node_id: UUID
    tenant_id: UUID | None


@dataclass(frozen=True, slots=True)
class ListChildrenRequest:
    tenant_id: UUID | None
    parent_id: UUID | None = None
    node_type: CurriculumNodeType | None = None


@dataclass(frozen=True, slots=True)
class CurriculumNodeSummary:
    id: UUID
    node_type: CurriculumNodeType
    parent_id: UUID | None
    name: str
    description: str | None
    order_index: int
    created_at: datetime
