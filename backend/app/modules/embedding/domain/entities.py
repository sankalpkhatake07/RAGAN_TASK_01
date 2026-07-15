"""Embedding domain entities.

Plain dataclasses extending `app.domain.base_entity.AggregateRoot`
(CODING_STANDARDS.md §11), matching every prior module's convention.
`EmbeddingJob.status` reuses the foundation `ProcessingStatus` enum.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.domain.base_entity import AggregateRoot
from app.domain.enums import ProcessingStatus
from app.modules.embedding.domain.constants import QDRANT_COLLECTION_PREFIX
from app.modules.embedding.domain.enums import EmbeddingProvider
from app.shared.utils.datetime_utils import utc_now


@dataclass(kw_only=True)
class EmbeddingVersion(AggregateRoot):
    """A distinct `(provider, model_name, dimension)` combination that has
    ever been used to generate embeddings. At most one version is
    `is_active` at a time — the single-active invariant enforced at the
    application layer, the same pattern already established for
    `PromptVersion` (Milestone 3), since it requires sibling-row
    knowledge no single entity has."""

    provider: EmbeddingProvider
    model_name: str
    dimension: int
    is_active: bool = False

    @property
    def collection_name(self) -> str:
        return f"{QDRANT_COLLECTION_PREFIX}{self.id}"


@dataclass(kw_only=True)
class EmbeddingJob(AggregateRoot):
    """A single embedding-generation run over one chunking `ProcessingJob`."""

    tenant_id: UUID | None = None
    processing_job_id: UUID
    """No FK — `processing_jobs` is owned by a different module
    (`app.modules.chunking`); cross-module FKs are avoided per
    `ARCHITECTURE.md` §3, the same rule chunking itself followed for
    `ocr_job_id`."""

    embedding_version_id: UUID
    status: ProcessingStatus = ProcessingStatus.QUEUED
    total_chunks: int = 0
    embedded_count: int = 0
    skipped_count: int = 0
    """Chunks skipped because they were already embedded under this
    version (incremental indexing) or because an identical-content chunk
    already had a vector (duplicate detection)."""

    retry_count: int = 0
    max_retries: int = 3
    error_message: str | None = None
    created_by: UUID
    cancelled_at: datetime | None = None
    completed_at: datetime | None = None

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

    def start_processing(self, *, total_chunks: int) -> None:
        if self.status != ProcessingStatus.QUEUED:
            raise ValueError(f"Cannot start processing from status {self.status!r}")
        if self.is_cancelled:
            raise ValueError("Cannot start processing a cancelled job")
        self.status = ProcessingStatus.PROCESSING
        self.total_chunks = total_chunks
        self.touch()

    def record_progress(self, *, embedded_count: int, skipped_count: int) -> None:
        """Update running counts mid-job (per-batch progress tracking),
        without changing `status` — mirrors `OCRJob.record_page_completed`."""

        self.embedded_count = embedded_count
        self.skipped_count = skipped_count
        self.touch()

    def complete(self, *, embedded_count: int, skipped_count: int, degraded: bool) -> None:
        self.status = ProcessingStatus.DEGRADED if degraded else ProcessingStatus.COMPLETED
        self.embedded_count = embedded_count
        self.skipped_count = skipped_count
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
        self.embedded_count = 0
        self.skipped_count = 0
        self.touch()


@dataclass(kw_only=True)
class Embedding(AggregateRoot):
    """One chunk's vector, recorded in Postgres as metadata — the vector
    itself lives in Qdrant (`qdrant_point_id`); this row is what makes
    "is this chunk already embedded under this version" a fast, indexed
    Postgres lookup instead of a Qdrant scroll."""

    tenant_id: UUID | None = None
    chunk_id: UUID
    """No FK — `chunks` is owned by `app.modules.chunking`."""

    embedding_job_id: UUID
    embedding_version_id: UUID
    qdrant_point_id: UUID
    content_hash: str
    """Copy of `Chunk.content_hash` at embedding time — the duplicate-
    detection key (design explanation §4): a second chunk with the same
    content under the same version reuses this row's vector rather than
    recomputing it."""

    vector_checksum: str
    vector_dimension: int
    vector_norm: float
