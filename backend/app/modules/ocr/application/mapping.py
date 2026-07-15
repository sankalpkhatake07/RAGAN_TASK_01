"""Shared domain-entity-to-DTO mapping helpers, used by more than one use case."""

from app.modules.ocr.application.dtos import OCRJobSummary
from app.modules.ocr.domain.entities import OCRJob


def to_job_summary(job: OCRJob) -> OCRJobSummary:
    return OCRJobSummary(
        id=job.id,
        status=job.status.value,
        source_file_type=job.source_file_type.value,
        source_file_size_bytes=job.source_file_size_bytes,
        hint_subject=job.hint_subject,
        overall_confidence=job.overall_confidence,
        language_detected=job.language_detected,
        engine_used=job.engine_used,
        warnings=job.warnings,
        retry_count=job.retry_count,
        pages_total=job.pages_total,
        pages_completed=job.pages_completed,
        is_cancelled=job.is_cancelled,
        created_at=job.created_at,
        updated_at=job.updated_at,
        completed_at=job.completed_at,
    )
