from datetime import datetime
from uuid import UUID

from sqlalchemy import Index, Integer, func
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.shared.utils.id_utils import generate_entity_id


class CurriculumNodeModel(Base):
    __tablename__ = "curriculum_nodes"
    __table_args__ = (
        Index("ix_curriculum_nodes_parent_id", "parent_id"),
        Index("ix_curriculum_nodes_tenant_id_node_type", "tenant_id", "node_type"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    tenant_id: Mapped[UUID | None] = mapped_column(nullable=True)
    node_type: Mapped[str]
    parent_id: Mapped[UUID | None] = mapped_column(nullable=True)
    name: Mapped[str]
    description: Mapped[str | None] = mapped_column(nullable=True)
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[UUID]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
