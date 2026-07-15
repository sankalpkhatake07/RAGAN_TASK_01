"""SQLAlchemy ORM models for the retrieval module's two tables
(design explanation §6, `docs/DATABASE.md`)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Index, func
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.shared.utils.id_utils import generate_entity_id


class SearchQueryModel(Base):
    __tablename__ = "search_queries"
    __table_args__ = (Index("ix_search_queries_actor_id_created_at", "actor_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    tenant_id: Mapped[UUID | None] = mapped_column(nullable=True)
    actor_id: Mapped[UUID]
    query_text: Mapped[str]
    filters: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    top_k: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class RetrievalLogModel(Base):
    __tablename__ = "retrieval_logs"
    __table_args__ = (
        Index("ix_retrieval_logs_search_query_id", "search_query_id"),
        Index("ix_retrieval_logs_created_at", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    search_query_id: Mapped[UUID] = mapped_column(
        ForeignKey("search_queries.id", ondelete="CASCADE"), unique=True
    )
    embedding_version_id: Mapped[UUID | None] = mapped_column(nullable=True)
    dense_result_count: Mapped[int]
    sparse_result_count: Mapped[int]
    fused_result_count: Mapped[int]
    final_result_count: Mapped[int]
    confidence_score: Mapped[float] = mapped_column(Float)
    cache_hit: Mapped[bool] = mapped_column(Boolean, default=False)
    latency_ms: Mapped[int]
    result_chunk_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
