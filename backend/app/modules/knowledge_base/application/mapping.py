from app.modules.knowledge_base.application.dtos import DocumentSummary
from app.modules.knowledge_base.domain.entities import Document


def to_document_summary(document: Document) -> DocumentSummary:
    return DocumentSummary(
        id=document.id,
        title=document.title,
        subject=document.subject,
        grade_level=document.grade_level,
        version=document.version,
        status=document.status,
        source_ocr_job_id=document.source_ocr_job_id,
        processing_job_id=document.processing_job_id,
        superseded_by_document_id=document.superseded_by_document_id,
        created_at=document.created_at,
    )
