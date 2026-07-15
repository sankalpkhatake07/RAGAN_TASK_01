from datetime import datetime
from uuid import UUID

from sqlalchemy import Index, Integer, func
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.shared.utils.id_utils import generate_entity_id


class DocumentModel(Base):
    __tablename__ = "documents"
    __table_args__ = (
        Index("ix_documents_tenant_id_title", "tenant_id", "title"),
        Index("ix_documents_status", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    tenant_id: Mapped[UUID | None] = mapped_column(nullable=True)
    title: Mapped[str]
    subject: Mapped[str | None] = mapped_column(nullable=True)
    grade_level: Mapped[str | None] = mapped_column(nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str]
    created_by: Mapped[UUID]
    source_ocr_job_id: Mapped[UUID | None] = mapped_column(nullable=True)
    processing_job_id: Mapped[UUID | None] = mapped_column(nullable=True)
    superseded_by_document_id: Mapped[UUID | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
