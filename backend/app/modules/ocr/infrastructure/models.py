"""SQLAlchemy ORM models for the OCR module's four tables
(`OCR_DESIGN.md`, `docs/DATABASE.md`).
"""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import JSON, ForeignKey, Index, Numeric, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import ProcessingStatus
from app.infrastructure.db.base import Base
from app.shared.utils.id_utils import generate_entity_id


class OCRJobModel(Base):
    __tablename__ = "ocr_jobs"
    __table_args__ = (
        Index("ix_ocr_jobs_user_id_status", "user_id", "status"),
        Index("ix_ocr_jobs_tenant_id_source_sha256_hash", "tenant_id", "source_sha256_hash"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    tenant_id: Mapped[UUID | None] = mapped_column(nullable=True)
    user_id: Mapped[UUID]
    question_id: Mapped[UUID | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(default=ProcessingStatus.QUEUED.value)
    source_file_type: Mapped[str]
    source_storage_key: Mapped[str]
    source_mime_type: Mapped[str]
    source_file_size_bytes: Mapped[int]
    source_sha256_hash: Mapped[str]
    hint_subject: Mapped[str | None] = mapped_column(nullable=True)
    overall_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    language_detected: Mapped[str | None] = mapped_column(nullable=True)
    engine_used: Mapped[list[str]] = mapped_column(JSON, default=list)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
    retry_count: Mapped[int] = mapped_column(default=0)
    max_retries: Mapped[int] = mapped_column(default=3)
    error_message: Mapped[str | None] = mapped_column(nullable=True)
    pages_total: Mapped[int | None] = mapped_column(nullable=True)
    pages_completed: Mapped[int] = mapped_column(default=0)
    cancelled_at: Mapped[datetime | None] = mapped_column(nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class OCRPageModel(Base):
    __tablename__ = "ocr_pages"
    __table_args__ = (
        UniqueConstraint("ocr_job_id", "page_number", name="uq_ocr_pages_job_id_page_number"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    ocr_job_id: Mapped[UUID] = mapped_column(ForeignKey("ocr_jobs.id", ondelete="CASCADE"))
    page_number: Mapped[int]
    width_px: Mapped[int]
    height_px: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class OCRRegionModel(Base):
    __tablename__ = "ocr_regions"
    __table_args__ = (Index("ix_ocr_regions_ocr_page_id", "ocr_page_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    ocr_page_id: Mapped[UUID] = mapped_column(ForeignKey("ocr_pages.id", ondelete="CASCADE"))
    region_type: Mapped[str]
    text: Mapped[str | None] = mapped_column(nullable=True)
    bounding_box: Mapped[list[float]] = mapped_column(JSON)
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4))
    reading_order: Mapped[int]
    engine_used: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class OCRResultModel(Base):
    __tablename__ = "ocr_results"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    ocr_job_id: Mapped[UUID] = mapped_column(
        ForeignKey("ocr_jobs.id", ondelete="CASCADE"), unique=True
    )
    full_text: Mapped[str]
    overall_confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4))
    language: Mapped[str | None] = mapped_column(nullable=True)
    page_count: Mapped[int]
    region_count: Mapped[int]
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
