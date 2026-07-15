"""Curriculum Management domain entities — Subject/Chapter/Topic
Management (Milestone 12, Admin Features) as one hierarchical module
(see `domain.enums.CurriculumNodeType` for the scope rationale).
"""

from dataclasses import dataclass
from uuid import UUID

from app.domain.base_entity import AggregateRoot
from app.modules.curriculum.domain.enums import CurriculumNodeType
from app.modules.curriculum.domain.exceptions import InvalidParentNodeTypeError

_EXPECTED_PARENT_TYPE: dict[CurriculumNodeType, CurriculumNodeType | None] = {
    CurriculumNodeType.SUBJECT: None,
    CurriculumNodeType.CHAPTER: CurriculumNodeType.SUBJECT,
    CurriculumNodeType.TOPIC: CurriculumNodeType.CHAPTER,
}


@dataclass(kw_only=True)
class CurriculumNode(AggregateRoot):
    tenant_id: UUID | None = None
    node_type: CurriculumNodeType
    parent_id: UUID | None = None
    name: str
    description: str | None = None
    order_index: int = 0
    created_by: UUID

    def validate_parent_type(self, parent_node_type: CurriculumNodeType | None) -> None:
        expected = _EXPECTED_PARENT_TYPE[self.node_type]
        if expected is None:
            if self.parent_id is not None:
                raise InvalidParentNodeTypeError(
                    f"{self.node_type.value} nodes must not have a parent"
                )
            return
        if self.parent_id is None or parent_node_type is not expected:
            raise InvalidParentNodeTypeError(
                f"{self.node_type.value} nodes must have a {expected.value} parent"
            )

    def update(self, *, name: str, description: str | None, order_index: int) -> None:
        self.name = name
        self.description = description
        self.order_index = order_index
        self.touch()
