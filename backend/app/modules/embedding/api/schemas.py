"""Pydantic response DTOs for the embedding API."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class EmbeddingJobResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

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


class SubmitEmbeddingJobRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    processing_job_id: UUID
    embedding_version_id: UUID | None = None


class ReindexRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    processing_job_id: UUID
    embedding_version_id: UUID | None = None


class DeleteEmbeddingsRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    processing_job_id: UUID


class DeleteEmbeddingsResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deleted_count: int


class CollectionStatsResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    embedding_version_id: UUID
    collection_name: str
    provider: str
    model_name: str
    dimension: int
    points_count: int | None
    vectors_count: int | None
    status: str | None
