"""Shared domain-entity-to-DTO mapping helpers, used by more than one use case."""

from app.modules.chunking.application.dtos import (
    ChunkMetadataSummary,
    ChunkSummary,
    ProcessingJobSummary,
)
from app.modules.chunking.domain.entities import Chunk, ChunkMetadata, ProcessingJob


def to_job_summary(job: ProcessingJob) -> ProcessingJobSummary:
    return ProcessingJobSummary(
        id=job.id,
        ocr_job_id=job.ocr_job_id,
        document_id=job.document_id,
        status=job.status.value,
        chunking_strategy=job.chunking_strategy.value,
        retry_count=job.retry_count,
        error_message=job.error_message,
        chunks_created=job.chunks_created,
        created_at=job.created_at,
        updated_at=job.updated_at,
        completed_at=job.completed_at,
    )


def to_metadata_summary(metadata: ChunkMetadata) -> ChunkMetadataSummary:
    return ChunkMetadataSummary(
        subject=metadata.subject,
        chapter=metadata.chapter,
        topic=metadata.topic,
        section=metadata.section,
        heading_level=metadata.heading_level,
        page_start=metadata.page_start,
        page_end=metadata.page_end,
        chunk_type=metadata.chunk_type.value,
        language=metadata.language,
        difficulty=metadata.difficulty,
        curriculum=metadata.curriculum,
        board=metadata.board,
        grade=metadata.grade,
        source=metadata.source,
        version=metadata.version,
        processing_version=metadata.processing_version,
        source_engine=metadata.source_engine,
        processing_timestamp=metadata.processing_timestamp,
    )


def to_chunk_summary(chunk: Chunk, metadata: ChunkMetadata | None) -> ChunkSummary:
    return ChunkSummary(
        id=chunk.id,
        processing_job_id=chunk.processing_job_id,
        parent_chunk_id=chunk.parent_chunk_id,
        sequence_number=chunk.sequence_number,
        document_sequence=chunk.document_sequence,
        content=chunk.content,
        content_hash=chunk.content_hash,
        estimated_tokens=chunk.estimated_tokens,
        estimated_words=chunk.estimated_words,
        estimated_characters=chunk.estimated_characters,
        metadata=to_metadata_summary(metadata) if metadata else None,
    )
