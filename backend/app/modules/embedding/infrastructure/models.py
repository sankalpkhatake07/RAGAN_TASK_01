"""SQLAlchemy ORM models for the embedding module's three tables
(design explanation §6, `docs/DATABASE.md`).
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Float, ForeignKey, Index, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import ProcessingStatus
from app.infrastructure.db.base import Base
from app.shared.utils.id_utils import generate_entity_id


class EmbeddingVersionModel(Base):
    __tablename__ = "embedding_versions"
    __table_args__ = (Index("ix_embedding_versions_is_active", "is_active"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    provider: Mapped[str]
    model_name: Mapped[str]
    dimension: Mapped[int]
    is_active: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class EmbeddingJobModel(Base):
    __tablename__ = "embedding_jobs"
    __table_args__ = (
        Index("ix_embedding_jobs_created_by_status", "created_by", "status"),
        Index("ix_embedding_jobs_processing_job_id", "processing_job_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    tenant_id: Mapped[UUID | None] = mapped_column(nullable=True)
    processing_job_id: Mapped[UUID]
    embedding_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("embedding_versions.id", ondelete="RESTRICT")
    )
    status: Mapped[str] = mapped_column(default=ProcessingStatus.QUEUED.value)
    total_chunks: Mapped[int] = mapped_column(default=0)
    embedded_count: Mapped[int] = mapped_column(default=0)
    skipped_count: Mapped[int] = mapped_column(default=0)
    retry_count: Mapped[int] = mapped_column(default=0)
    max_retries: Mapped[int] = mapped_column(default=3)
    error_message: Mapped[str | None] = mapped_column(nullable=True)
    created_by: Mapped[UUID]
    cancelled_at: Mapped[datetime | None] = mapped_column(nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class EmbeddingModel(Base):
    __tablename__ = "embeddings"
    __table_args__ = (
        UniqueConstraint(
            "chunk_id", "embedding_version_id", name="uq_embeddings_chunk_id_version_id"
        ),
        Index("ix_embeddings_content_hash_version_id", "content_hash", "embedding_version_id"),
        Index("ix_embeddings_embedding_job_id", "embedding_job_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    tenant_id: Mapped[UUID | None] = mapped_column(nullable=True)
    chunk_id: Mapped[UUID]
    embedding_job_id: Mapped[UUID] = mapped_column(
        ForeignKey("embedding_jobs.id", ondelete="CASCADE")
    )
    embedding_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("embedding_versions.id", ondelete="RESTRICT")
    )
    qdrant_point_id: Mapped[UUID]
    content_hash: Mapped[str]
    vector_checksum: Mapped[str]
    vector_dimension: Mapped[int]
    vector_norm: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
