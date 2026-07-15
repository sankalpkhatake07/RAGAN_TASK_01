"""Pydantic response DTOs for the chunking API."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProcessingJobResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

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


class ChunkMetadataResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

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


class ChunkResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    parent_chunk_id: UUID | None
    sequence_number: int
    document_sequence: int
    content: str
    content_hash: str
    estimated_tokens: int
    estimated_words: int
    estimated_characters: int
    metadata: ChunkMetadataResponseSchema | None


class ProcessingJobDetailResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job: ProcessingJobResponseSchema
    chunks: list[ChunkResponseSchema]


class SubmitProcessingJobRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ocr_job_id: UUID
    document_id: UUID | None = None
    chunking_strategy: str = Field(default="recursive")
