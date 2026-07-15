"""Retrieval domain entities.

Both are immutable, append-only audit records (no state machine, unlike
every processing-job aggregate in prior milestones) — a search either
happened or it didn't; there is no "in progress"/"retry" lifecycle for a
synchronous, query-time operation.
"""

from dataclasses import dataclass, field
from uuid import UUID

from app.domain.base_entity import AggregateRoot


@dataclass(kw_only=True)
class SearchQuery(AggregateRoot):
    tenant_id: UUID | None = None
    actor_id: UUID
    query_text: str
    filters: dict[str, object] = field(default_factory=dict)
    top_k: int


@dataclass(kw_only=True)
class RetrievalLog(AggregateRoot):
    search_query_id: UUID
    embedding_version_id: UUID | None = None
    dense_result_count: int
    sparse_result_count: int
    fused_result_count: int
    final_result_count: int
    confidence_score: float
    cache_hit: bool
    latency_ms: int
    result_chunk_ids: list[UUID] = field(default_factory=list)
