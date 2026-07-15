"""Application-layer request/response DTOs.

Plain dataclasses (CODING_STANDARDS.md §11) — Pydantic API schemas map to
and from these at the API boundary, never the other way around.
"""

from dataclasses import dataclass, field
from uuid import UUID

from app.modules.retrieval.domain.constants import DEFAULT_CONTEXT_TOKEN_BUDGET, DEFAULT_TOP_K


@dataclass(frozen=True, slots=True)
class SearchFiltersRequest:
    subject: str | None = None
    chapter: str | None = None
    topic: str | None = None
    grade: str | None = None
    language: str | None = None
    processing_job_id: UUID | None = None
    version: int | None = None


@dataclass(frozen=True, slots=True)
class SearchRequest:
    actor_id: UUID
    tenant_id: UUID | None
    query_text: str
    filters: SearchFiltersRequest = field(default_factory=SearchFiltersRequest)
    top_k: int = DEFAULT_TOP_K


@dataclass(frozen=True, slots=True)
class SearchResultItem:
    chunk_id: UUID
    processing_job_id: UUID | None
    content: str
    score: float
    chunk_type: str | None
    chapter: str | None
    section: str | None


@dataclass(frozen=True, slots=True)
class SearchResponse:
    search_query_id: UUID
    results: list[SearchResultItem]
    confidence_score: float
    cache_hit: bool
    latency_ms: int


@dataclass(frozen=True, slots=True)
class RetrieveContextRequest:
    actor_id: UUID
    tenant_id: UUID | None
    query_text: str
    filters: SearchFiltersRequest = field(default_factory=SearchFiltersRequest)
    top_k: int = DEFAULT_TOP_K
    token_budget: int = DEFAULT_CONTEXT_TOKEN_BUDGET


@dataclass(frozen=True, slots=True)
class ContextBlockResult:
    content: str
    chunk_ids: list[UUID]
    score: float
    chunk_type: str | None
    chapter: str | None
    section: str | None


@dataclass(frozen=True, slots=True)
class RetrieveContextResponse:
    search_query_id: UUID
    blocks: list[ContextBlockResult]
    confidence_score: float
    total_estimated_tokens: int
    cache_hit: bool
    latency_ms: int


@dataclass(frozen=True, slots=True)
class DebugRetrievalRequest:
    search_query_id: UUID
    actor_id: UUID
    tenant_id: UUID | None
    can_view_any: bool


@dataclass(frozen=True, slots=True)
class DebugRetrievalResponse:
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


@dataclass(frozen=True, slots=True)
class SearchStatisticsRequest:
    tenant_id: UUID | None
    since_hours: int = 24


@dataclass(frozen=True, slots=True)
class SearchStatisticsResponse:
    total_searches: int
    cache_hit_count: int
    cache_hit_rate: float
    average_latency_ms: float
    average_confidence_score: float
