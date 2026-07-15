"""Application-layer request/response DTOs.

Plain dataclasses (CODING_STANDARDS.md §11) — Pydantic API schemas map to
and from these at the API boundary, never the other way around.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class SubmitEmbeddingJobRequest:
    actor_id: UUID
    tenant_id: UUID | None
    processing_job_id: UUID
    embedding_version_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class EmbeddingJobSummary:
    id: UUID
    processing_job_id: UUID
    embedding_version_id: UUID
    status: str
    total_chunks: int
    embedded_count: int
    skipped_count: int
    retry_count: int
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


@dataclass(frozen=True, slots=True)
class ListEmbeddingJobsRequest:
    actor_id: UUID
    tenant_id: UUID | None
    can_view_any: bool
    status: str | None = None
    limit: int = 20
    cursor: UUID | None = None


@dataclass(frozen=True, slots=True)
class GetEmbeddingJobRequest:
    job_id: UUID
    actor_id: UUID
    tenant_id: UUID | None
    can_view_any: bool


@dataclass(frozen=True, slots=True)
class CancelEmbeddingJobRequest:
    job_id: UUID
    actor_id: UUID
    tenant_id: UUID | None


@dataclass(frozen=True, slots=True)
class RetryEmbeddingJobRequest:
    job_id: UUID
    actor_id: UUID
    tenant_id: UUID | None


@dataclass(frozen=True, slots=True)
class ReindexRequest:
    actor_id: UUID
    tenant_id: UUID | None
    processing_job_id: UUID
    embedding_version_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class DeleteEmbeddingsRequest:
    actor_id: UUID
    tenant_id: UUID | None
    processing_job_id: UUID


@dataclass(frozen=True, slots=True)
class DeleteEmbeddingsResult:
    deleted_count: int


@dataclass(frozen=True, slots=True)
class CollectionStatsRequest:
    embedding_version_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class CollectionStatsResult:
    embedding_version_id: UUID
    collection_name: str
    provider: str
    model_name: str
    dimension: int
    points_count: int | None
    vectors_count: int | None
    status: str | None
