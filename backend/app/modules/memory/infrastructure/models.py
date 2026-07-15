"""SQLAlchemy ORM model for `memory_items` (`DATABASE.md`, reserved
from Milestone 0, implemented here in Milestone 11).
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Float, Index, Integer, func
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.shared.utils.id_utils import generate_entity_id


class MemoryItemModel(Base):
    __tablename__ = "memory_items"
    __table_args__ = (
        Index("ix_memory_items_conversation_id_sequence", "conversation_id", "sequence_number"),
        Index("ix_memory_items_user_id_memory_type", "user_id", "memory_type"),
        Index("ix_memory_items_expires_at", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    conversation_id: Mapped[UUID]
    user_id: Mapped[UUID]
    tenant_id: Mapped[UUID | None] = mapped_column(nullable=True)
    memory_type: Mapped[str]
    content: Mapped[str]
    role: Mapped[str | None] = mapped_column(nullable=True)
    sequence_number: Mapped[int] = mapped_column(Integer)
    importance_score: Mapped[float] = mapped_column(Float, default=1.0)
    vector_ref: Mapped[str | None] = mapped_column(nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
