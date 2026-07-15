"""In-memory fakes for retrieval application-layer unit tests.

`RetrievalUnitOfWork` (infrastructure) is a concrete class, not a port —
the same documented DIP gap every prior module's fakes note. Test files
are excluded from `mypy --strict` (`pyproject.toml`).
"""

from datetime import datetime
from types import TracebackType
from typing import Any
from uuid import UUID

from app.domain.audit_log_entry import AuditLogEntry
from app.modules.chunking.application.dtos import ChunkSearchResult
from app.modules.embedding.application.use_cases.embed_query_use_case import EmbeddedQuery
from app.modules.retrieval.domain.entities import RetrievalLog, SearchQuery
from app.modules.retrieval.domain.ports.repositories import RetrievalStats
from app.modules.retrieval.infrastructure.qdrant_search_client import QdrantMatch
from app.modules.retrieval.infrastructure.retrieval_cache import CachedRanking


class FakeSearchQueryRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, SearchQuery] = {}

    async def get_by_id(self, entity_id: UUID) -> SearchQuery | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: SearchQuery) -> SearchQuery:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_id_for_tenant(
        self, search_query_id: UUID, *, tenant_id: UUID | None
    ) -> SearchQuery | None:
        query = self.by_id.get(search_query_id)
        return query if query is not None and query.tenant_id == tenant_id else None


class FakeRetrievalLogRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, RetrievalLog] = {}
        self.stats: RetrievalStats = RetrievalStats(
            total_searches=0,
            cache_hit_count=0,
            average_latency_ms=0.0,
            average_confidence_score=0.0,
        )

    async def get_by_id(self, entity_id: UUID) -> RetrievalLog | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: RetrievalLog) -> RetrievalLog:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_search_query_id(self, search_query_id: UUID) -> RetrievalLog | None:
        return next(
            (log for log in self.by_id.values() if log.search_query_id == search_query_id), None
        )

    async def stats_since(self, since: datetime, *, tenant_id: UUID | None) -> RetrievalStats:
        return self.stats


class FakeAuditLogRepository:
    def __init__(self) -> None:
        self.entries: list[AuditLogEntry] = []

    async def get_by_id(self, entity_id: UUID) -> AuditLogEntry | None:
        return next((e for e in self.entries if e.id == entity_id), None)

    async def add(self, entity: AuditLogEntry) -> AuditLogEntry:
        self.entries.append(entity)
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.entries = [e for e in self.entries if e.id != entity_id]

    async def list_for_actor(self, actor_id: UUID, *, since: datetime | None = None) -> list:
        return [e for e in self.entries if e.actor_id == actor_id]


class FakeRetrievalUnitOfWork:
    def __init__(self) -> None:
        self.search_queries = FakeSearchQueryRepository()
        self.retrieval_logs = FakeRetrievalLogRepository()
        self.audit_logs = FakeAuditLogRepository()
        self.committed = False

    async def __aenter__(self) -> "FakeRetrievalUnitOfWork":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    async def commit(self) -> None:
        self.committed = True

    async def rollback(self) -> None:
        pass


class FakeEmbedQueryUseCase:
    def __init__(
        self, *, vector: list[float] | None = None, embedding_version_id: UUID | None = None
    ) -> None:
        self.vector = vector or [1.0, 0.0, 0.0, 0.0]
        self.embedding_version_id = embedding_version_id or UUID(int=1)
        self.calls: list[str] = []

    async def execute(self, request: Any) -> EmbeddedQuery:
        self.calls.append(request.query_text)
        return EmbeddedQuery(
            vector=self.vector,
            embedding_version_id=self.embedding_version_id,
            collection_name=f"chunks_v{self.embedding_version_id}",
            dimension=len(self.vector),
        )


class FakeQdrantSearchClient:
    def __init__(self, matches: list[QdrantMatch] | None = None) -> None:
        self._matches = matches or []
        self.search_calls: list[str] = []

    def build_filter(self, filters: Any) -> None:
        return None

    async def search(
        self, collection_name: str, *, vector: list[float], limit: int, query_filter: Any
    ) -> list[QdrantMatch]:
        self.search_calls.append(collection_name)
        return self._matches[:limit]


class FakeSearchChunksByKeywordUseCase:
    def __init__(self, results: list[ChunkSearchResult] | None = None) -> None:
        self._results = results or []
        self.calls: list[str] = []

    async def execute(self, request: Any) -> list[ChunkSearchResult]:
        self.calls.append(request.query_text)
        return self._results[: request.limit]


class FakeGetChunksByIdsUseCase:
    def __init__(self, chunks: list[Any] | None = None) -> None:
        self._chunks = chunks or []

    async def execute(self, request: Any) -> list[Any]:
        requested = set(request.chunk_ids)
        return [chunk for chunk in self._chunks if chunk.id in requested]


class FakeReRanker:
    def __init__(self, *, score_fn: Any = None) -> None:
        self._score_fn = score_fn

    async def score(self, query_text: str, candidates: list[str]) -> list[float]:
        if self._score_fn is not None:
            return [self._score_fn(c) for c in candidates]
        return [1.0 for _ in candidates]


class FakeRetrievalCache:
    def __init__(self) -> None:
        self._ranking: dict[str, CachedRanking] = {}
        self._vectors: dict[str, list[float]] = {}

    async def get_ranking(self, cache_key: str) -> CachedRanking | None:
        return self._ranking.get(cache_key)

    async def set_ranking(self, cache_key: str, ranking: CachedRanking) -> None:
        self._ranking[cache_key] = ranking

    async def get_query_vector(
        self, embedding_version_id: UUID, query_text_hash: str
    ) -> list[float] | None:
        return self._vectors.get(f"{embedding_version_id}:{query_text_hash}")

    async def set_query_vector(
        self, embedding_version_id: UUID, query_text_hash: str, vector: list[float]
    ) -> None:
        self._vectors[f"{embedding_version_id}:{query_text_hash}"] = vector
