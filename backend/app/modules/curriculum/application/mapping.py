from app.modules.curriculum.application.dtos import CurriculumNodeSummary
from app.modules.curriculum.domain.entities import CurriculumNode


def to_node_summary(node: CurriculumNode) -> CurriculumNodeSummary:
    return CurriculumNodeSummary(
        id=node.id,
        node_type=node.node_type,
        parent_id=node.parent_id,
        name=node.name,
        description=node.description,
        order_index=node.order_index,
        created_at=node.created_at,
    )
