"""Shared domain-entity-to-DTO mapping helpers, used by more than one use case."""

from app.modules.embedding.application.dtos import EmbeddingJobSummary
from app.modules.embedding.domain.entities import EmbeddingJob


def to_job_summary(job: EmbeddingJob) -> EmbeddingJobSummary:
    return EmbeddingJobSummary(
        id=job.id,
        processing_job_id=job.processing_job_id,
        embedding_version_id=job.embedding_version_id,
        status=job.status.value,
        total_chunks=job.total_chunks,
        embedded_count=job.embedded_count,
        skipped_count=job.skipped_count,
        retry_count=job.retry_count,
        error_message=job.error_message,
        created_at=job.created_at,
        updated_at=job.updated_at,
        completed_at=job.completed_at,
    )
