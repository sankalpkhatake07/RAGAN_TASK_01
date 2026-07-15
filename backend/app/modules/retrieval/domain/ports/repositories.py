"""Repository ports for the retrieval aggregates."""

from abc import abstractmethod
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.domain.ports.repository import RepositoryPort
from app.modules.retrieval.domain.entities import RetrievalLog, SearchQuery


class SearchQueryRepositoryPort(RepositoryPort[SearchQuery]):
    @abstractmethod
    async def get_by_id_for_tenant(
        self, search_query_id: UUID, *, tenant_id: UUID | None
    ) -> SearchQuery | None: ...


@dataclass(frozen=True, slots=True)
class RetrievalStats:
    total_searches: int
    cache_hit_count: int
    average_latency_ms: float
    average_confidence_score: float


class RetrievalLogRepositoryPort(RepositoryPort[RetrievalLog]):
    @abstractmethod
    async def get_by_search_query_id(self, search_query_id: UUID) -> RetrievalLog | None: ...

    @abstractmethod
    async def stats_since(self, since: datetime, *, tenant_id: UUID | None) -> RetrievalStats: ...
