"""Pydantic response/request DTOs for the retrieval API."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.modules.retrieval.domain.constants import DEFAULT_CONTEXT_TOKEN_BUDGET, DEFAULT_TOP_K


class SearchFiltersSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str | None = None
    chapter: str | None = None
    topic: str | None = None
    grade: str | None = None
    language: str | None = None
    processing_job_id: UUID | None = None
    version: int | None = None


class SearchRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query_text: str
    filters: SearchFiltersSchema = SearchFiltersSchema()
    top_k: int = DEFAULT_TOP_K


class SearchResultItemSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: UUID
    processing_job_id: UUID | None
    content: str
    score: float
    chunk_type: str | None
    chapter: str | None
    section: str | None


class SearchResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search_query_id: UUID
    results: list[SearchResultItemSchema]
    confidence_score: float
    cache_hit: bool
    latency_ms: int


class RetrieveContextRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query_text: str
    filters: SearchFiltersSchema = SearchFiltersSchema()
    top_k: int = DEFAULT_TOP_K
    token_budget: int = DEFAULT_CONTEXT_TOKEN_BUDGET


class ContextBlockSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str
    chunk_ids: list[UUID]
    score: float
    chunk_type: str | None
    chapter: str | None
    section: str | None


class RetrieveContextResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search_query_id: UUID
    blocks: list[ContextBlockSchema]
    confidence_score: float
    total_estimated_tokens: int
    cache_hit: bool
    latency_ms: int


class DebugRetrievalResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search_query_id: UUID
    query_text: str
    filters: dict[str, object]
    top_k: int
    embedding_version_id: UUID | None
    dense_result_count: int
    sparse_result_count: int
    fused_result_count: int
    final_result_count: int
    confidence_score: float
    cache_hit: bool
    latency_ms: int
    result_chunk_ids: list[UUID]


class SearchStatisticsResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_searches: int
    cache_hit_count: int
    cache_hit_rate: float
    average_latency_ms: float
    average_confidence_score: float
