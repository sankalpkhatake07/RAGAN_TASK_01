from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.modules.knowledge_base.domain.enums import DocumentStatus


@dataclass(frozen=True, slots=True)
class UploadDocumentRequest:
    actor_id: UUID
    tenant_id: UUID | None
    title: str
    subject: str | None
    grade_level: str | None
    file_content: bytes
    file_name: str
    declared_content_type: str


@dataclass(frozen=True, slots=True)
class DocumentSummary:
    id: UUID
    title: str
    subject: str | None
    grade_level: str | None
    version: int
    status: DocumentStatus
    source_ocr_job_id: UUID | None
    processing_job_id: UUID | None
    superseded_by_document_id: UUID | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class GetDocumentRequest:
    document_id: UUID
    actor_id: UUID
    tenant_id: UUID | None


@dataclass(frozen=True, slots=True)
class ListDocumentsRequest:
    tenant_id: UUID | None
    limit: int = 20
    offset: int = 0
