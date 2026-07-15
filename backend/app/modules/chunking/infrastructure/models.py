"""SQLAlchemy ORM models for the chunking module's four tables
(design explanation §5, `docs/DATABASE.md`).
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey, Index, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import ProcessingStatus
from app.infrastructure.db.base import Base
from app.shared.utils.id_utils import generate_entity_id


class ProcessingJobModel(Base):
    __tablename__ = "processing_jobs"
    __table_args__ = (
        Index("ix_processing_jobs_created_by_status", "created_by", "status"),
        Index("ix_processing_jobs_ocr_job_id", "ocr_job_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    tenant_id: Mapped[UUID | None] = mapped_column(nullable=True)
    ocr_job_id: Mapped[UUID]
    document_id: Mapped[UUID | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(default=ProcessingStatus.QUEUED.value)
    chunking_strategy: Mapped[str] = mapped_column(default="recursive")
    retry_count: Mapped[int] = mapped_column(default=0)
    max_retries: Mapped[int] = mapped_column(default=3)
    error_message: Mapped[str | None] = mapped_column(nullable=True)
    chunks_created: Mapped[int] = mapped_column(default=0)
    created_by: Mapped[UUID]
    cancelled_at: Mapped[datetime | None] = mapped_column(nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class ChunkModel(Base):
    __tablename__ = "chunks"
    __table_args__ = (
        Index("ix_chunks_processing_job_id_sequence", "processing_job_id", "sequence_number"),
        Index("ix_chunks_parent_chunk_id", "parent_chunk_id"),
        UniqueConstraint(
            "processing_job_id", "sequence_number", name="uq_chunks_job_id_sequence_number"
        ),
        Index(
            "ix_chunks_content_fts",
            text("to_tsvector('english', content)"),
            postgresql_using="gin",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    processing_job_id: Mapped[UUID] = mapped_column(
        ForeignKey("processing_jobs.id", ondelete="CASCADE")
    )
    parent_chunk_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("chunks.id", ondelete="SET NULL"), nullable=True
    )
    sequence_number: Mapped[int]
    document_sequence: Mapped[int]
    content: Mapped[str]
    content_hash: Mapped[str]
    estimated_tokens: Mapped[int]
    estimated_words: Mapped[int]
    estimated_characters: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class ChunkMetadataModel(Base):
    __tablename__ = "chunk_metadata"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    chunk_id: Mapped[UUID] = mapped_column(ForeignKey("chunks.id", ondelete="CASCADE"), unique=True)
    subject: Mapped[str | None] = mapped_column(nullable=True)
    chapter: Mapped[str | None] = mapped_column(nullable=True)
    topic: Mapped[str | None] = mapped_column(nullable=True)
    section: Mapped[str | None] = mapped_column(nullable=True)
    heading_level: Mapped[int | None] = mapped_column(nullable=True)
    page_start: Mapped[int | None] = mapped_column(nullable=True)
    page_end: Mapped[int | None] = mapped_column(nullable=True)
    chunk_type: Mapped[str]
    language: Mapped[str | None] = mapped_column(nullable=True)
    difficulty: Mapped[str | None] = mapped_column(nullable=True)
    curriculum: Mapped[str | None] = mapped_column(nullable=True)
    board: Mapped[str | None] = mapped_column(nullable=True)
    grade: Mapped[str | None] = mapped_column(nullable=True)
    source: Mapped[str] = mapped_column(default="ocr")
    version: Mapped[int] = mapped_column(default=1)
    processing_version: Mapped[int]
    source_engine: Mapped[str | None] = mapped_column(nullable=True)
    processing_timestamp: Mapped[datetime] = mapped_column(server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ChunkRelationModel(Base):
    __tablename__ = "chunk_relations"
    __table_args__ = (
        Index("ix_chunk_relations_from_chunk_id", "from_chunk_id"),
        Index("ix_chunk_relations_to_chunk_id", "to_chunk_id"),
        UniqueConstraint(
            "from_chunk_id",
            "to_chunk_id",
            "relation_type",
            name="uq_chunk_relations_from_to_type",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    from_chunk_id: Mapped[UUID] = mapped_column(ForeignKey("chunks.id", ondelete="CASCADE"))
    to_chunk_id: Mapped[UUID] = mapped_column(ForeignKey("chunks.id", ondelete="CASCADE"))
    relation_type: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
