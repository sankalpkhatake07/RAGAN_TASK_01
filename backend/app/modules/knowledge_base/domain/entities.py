"""Knowledge Base domain entities — Document Upload + Document
Versioning (Milestone 12, Admin Features). Closes the gap `RAG_DESIGN.md`
and `DATABASE.md` have referenced a `documents` table for since Milestone
0 without any module ever owning it; `chunking.ProcessingJob.document_id`
has been nullable/FK-less specifically for this integration since
Milestone 5.
"""

from dataclasses import dataclass
from uuid import UUID

from app.domain.base_entity import AggregateRoot
from app.modules.knowledge_base.domain.enums import DocumentStatus
from app.modules.knowledge_base.domain.exceptions import IllegalDocumentStateError


@dataclass(kw_only=True)
class Document(AggregateRoot):
    tenant_id: UUID | None = None
    title: str
    subject: str | None = None
    grade_level: str | None = None
    version: int = 1
    status: DocumentStatus = DocumentStatus.PROCESSING
    created_by: UUID
    source_ocr_job_id: UUID | None = None
    processing_job_id: UUID | None = None
    superseded_by_document_id: UUID | None = None

    def mark_ready(self, *, processing_job_id: UUID) -> None:
        if self.status is not DocumentStatus.PROCESSING:
            raise IllegalDocumentStateError(f"Cannot ready document {self.id} from {self.status}")
        self.processing_job_id = processing_job_id
        self.status = DocumentStatus.READY
        self.touch()

    def mark_failed(self) -> None:
        if self.status is DocumentStatus.READY:
            raise IllegalDocumentStateError(f"Cannot fail an already-ready document {self.id}")
        self.status = DocumentStatus.FAILED
        self.touch()

    def mark_superseded(self, *, by_document_id: UUID) -> None:
        self.status = DocumentStatus.SUPERSEDED
        self.superseded_by_document_id = by_document_id
        self.touch()
