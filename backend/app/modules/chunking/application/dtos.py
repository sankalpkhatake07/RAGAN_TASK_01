"""Application-layer request/response DTOs.

Plain dataclasses (CODING_STANDARDS.md §11) — Pydantic API schemas map to
and from these at the API boundary, never the other way around.
"""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class SubmitProcessingJobRequest:
    actor_id: UUID
    tenant_id: UUID | None
    ocr_job_id: UUID
    document_id: UUID | None = None
    chunking_strategy: str = "recursive"


@dataclass(frozen=True, slots=True)
class ChunkMetadataSummary:
    subject: str | None
    chapter: str | None
    topic: str | None
    section: str | None
    heading_level: int | None
    page_start: int | None
    page_end: int | None
    chunk_type: str
    language: str | None
    difficulty: str | None
    curriculum: str | None
    board: str | None
    grade: str | None
    source: str
    version: int
    processing_version: int
    source_engine: str | None
    processing_timestamp: datetime


@dataclass(frozen=True, slots=True)
class ChunkSummary:
    id: UUID
    processing_job_id: UUID
    parent_chunk_id: UUID | None
    sequence_number: int
    document_sequence: int
    content: str
    content_hash: str
    estimated_tokens: int
    estimated_words: int
    estimated_characters: int
    metadata: ChunkMetadataSummary | None


@dataclass(frozen=True, slots=True)
class ProcessingJobSummary:
    id: UUID
    ocr_job_id: UUID
    document_id: UUID | None
    status: str
    chunking_strategy: str
    retry_count: int
    error_message: str | None
    chunks_created: int
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


@dataclass(frozen=True, slots=True)
class ProcessingJobDetail:
    job: ProcessingJobSummary
    chunks: list[ChunkSummary] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ListProcessingJobsRequest:
    actor_id: UUID
    tenant_id: UUID | None
    can_view_any: bool
    status: str | None = None
    limit: int = 20
    cursor: UUID | None = None


@dataclass(frozen=True, slots=True)
class GetProcessingJobRequest:
    job_id: UUID
    actor_id: UUID
    tenant_id: UUID | None
    can_view_any: bool


@dataclass(frozen=True, slots=True)
class CancelProcessingJobRequest:
    job_id: UUID
    actor_id: UUID
    tenant_id: UUID | None


@dataclass(frozen=True, slots=True)
class RetryProcessingJobRequest:
    job_id: UUID
    actor_id: UUID
    tenant_id: UUID | None


@dataclass(frozen=True, slots=True)
class SearchChunksRequest:
    """Milestone 7's sparse-search leg — a global, cross-job keyword
    search, unlike every other chunking request which is scoped to one
    `processing_job_id`."""

    query_text: str
    subject: str | None = None
    chapter: str | None = None
    topic: str | None = None
    grade: str | None = None
    language: str | None = None
    processing_job_id: UUID | None = None
    version: int | None = None
    limit: int = 20


@dataclass(frozen=True, slots=True)
class ChunkSearchResult:
    chunk: ChunkSummary
    score: float
