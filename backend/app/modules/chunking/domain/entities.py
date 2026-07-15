"""Chunking domain entities.

Plain dataclasses extending `app.domain.base_entity.AggregateRoot`
(CODING_STANDARDS.md §11), matching every prior module's convention.
`ProcessingJob.status` reuses the foundation `ProcessingStatus` enum.
"""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from app.domain.base_entity import AggregateRoot
from app.domain.enums import ProcessingStatus
from app.modules.chunking.domain.constants import CHUNKING_PIPELINE_VERSION
from app.modules.chunking.domain.enums import ChunkingStrategy, ChunkRelationType, ChunkType
from app.shared.utils.datetime_utils import utc_now


@dataclass(kw_only=True)
class ProcessingJob(AggregateRoot):
    """A single chunking-pipeline run over one source `OCRJob`."""

    tenant_id: UUID | None = None
    ocr_job_id: UUID
    document_id: UUID | None = None
    """No FK yet — the Knowledge Base module that would own `documents`
    hasn't been implemented; kept nullable and FK-less for forward
    compatibility, the same pattern already established for
    `ocr_jobs.question_id`."""

    status: ProcessingStatus = ProcessingStatus.QUEUED
    chunking_strategy: ChunkingStrategy = ChunkingStrategy.RECURSIVE
    retry_count: int = 0
    max_retries: int = 3
    error_message: str | None = None
    chunks_created: int = 0
    created_by: UUID
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None

    @property
    def is_cancelled(self) -> bool:
        return self.cancelled_at is not None

    @property
    def is_terminal(self) -> bool:
        return self.status in (
            ProcessingStatus.COMPLETED,
            ProcessingStatus.DEGRADED,
            ProcessingStatus.FAILED,
        )

    def cancel(self) -> None:
        if self.status != ProcessingStatus.QUEUED:
            raise ValueError("Only a queued (not yet started) job can be cancelled")
        self.cancelled_at = utc_now()
        self.touch()

    def start_processing(self) -> None:
        if self.status != ProcessingStatus.QUEUED:
            raise ValueError(f"Cannot start processing from status {self.status!r}")
        if self.is_cancelled:
            raise ValueError("Cannot start processing a cancelled job")
        self.status = ProcessingStatus.PROCESSING
        self.touch()

    def complete(self, *, chunks_created: int, degraded: bool) -> None:
        self.status = ProcessingStatus.DEGRADED if degraded else ProcessingStatus.COMPLETED
        self.chunks_created = chunks_created
        self.completed_at = utc_now()
        self.touch()

    def record_failure(self, error_message: str) -> bool:
        """Record a processing failure. Returns `True` if retries are now
        exhausted (job is terminally `FAILED`), `False` if the job was
        reset to `QUEUED` for another attempt."""

        self.retry_count += 1
        self.error_message = error_message
        self.touch()
        if self.retry_count >= self.max_retries:
            self.status = ProcessingStatus.FAILED
            self.completed_at = utc_now()
            return True
        self.status = ProcessingStatus.QUEUED
        return False

    def retry(self) -> None:
        if self.status not in (ProcessingStatus.FAILED, ProcessingStatus.DEGRADED):
            raise ValueError(f"Cannot retry a job in status {self.status!r}")
        self.status = ProcessingStatus.QUEUED
        self.retry_count = 0
        self.error_message = None
        self.chunks_created = 0
        self.touch()


@dataclass(kw_only=True)
class Chunk(AggregateRoot):
    """A single unit of chunked content."""

    processing_job_id: UUID
    parent_chunk_id: UUID | None = None
    sequence_number: int
    """Position within this processing job's own output — resets to 0
    for each new job, even a rechunking of the same source."""

    document_sequence: int
    """Position within the logical source's full lineage across
    rechunkings. Equal to `sequence_number` today, since this milestone
    never rechunks the same source twice; the column exists now so a
    future rechunking milestone needs no schema migration to add it."""

    content: str
    content_hash: str
    estimated_tokens: int
    estimated_words: int
    estimated_characters: int


@dataclass(kw_only=True)
class ChunkMetadata(AggregateRoot):
    """Descriptive/taxonomy metadata for a `Chunk` — a 1:1 side table,
    deliberately separate from `Chunk` (hot, narrow content+position data)
    the same way `OCRResult` is kept separate from `OCRJob`."""

    chunk_id: UUID
    subject: str | None = None
    chapter: str | None = None
    topic: str | None = None
    section: str | None = None
    heading_level: int | None = None
    page_start: int | None = None
    page_end: int | None = None
    chunk_type: ChunkType = ChunkType.PARAGRAPH
    language: str | None = None
    difficulty: str | None = None
    curriculum: str | None = None
    board: str | None = None
    grade: str | None = None
    source: str = "ocr"
    version: int = 1
    """Which version of the *source content* this reflects — distinct
    from `processing_version` below."""

    processing_version: int = CHUNKING_PIPELINE_VERSION
    """Which version of the *chunking algorithm* produced this row."""

    source_engine: str | None = None
    """Comma-joined OCR engine(s) (`OCRJob.engine_used`) that produced the
    underlying text this chunk derives from."""

    processing_timestamp: datetime = field(default_factory=utc_now)


@dataclass(kw_only=True)
class ChunkRelation(AggregateRoot):
    """A non-hierarchical (or, for `PARENT_CHILD`, a denormalized-for-query
    convenience) relationship between two chunks."""

    from_chunk_id: UUID
    to_chunk_id: UUID
    relation_type: ChunkRelationType
