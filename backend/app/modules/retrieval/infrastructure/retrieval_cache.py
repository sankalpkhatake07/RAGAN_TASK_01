"""Redis-backed caching (design explanation §6): the query-vector cache
(avoids re-embedding identical query text) and the ranked-result
retrieval cache (avoids re-running embed/dense/sparse/fusion/re-rank for
an identical search), plus a small metadata cache for the active
embedding version lookup.
"""

import hashlib
import json
from typing import TypedDict
from uuid import UUID

from redis.asyncio import Redis


class CachedRanking(TypedDict):
    ranked: list[list[object]]
    """`[[chunk_id_str, score], ...]` — JSON round-trips tuples as lists."""

    dense_count: int
    sparse_count: int
    fused_count: int
    embedding_version_id: str | None


def hash_query(query_text: str, filters: dict[str, object], top_k: int) -> str:
    payload = json.dumps(
        {"query_text": query_text, "filters": filters, "top_k": top_k}, sort_keys=True
    )
    return hashlib.sha256(payload.encode()).hexdigest()


class RetrievalCache:
    def __init__(self, redis_client: Redis, *, ttl_seconds: int) -> None:
        self._redis = redis_client
        self._ttl_seconds = ttl_seconds

    async def get_ranking(self, cache_key: str) -> CachedRanking | None:
        raw = await self._redis.get(f"retrieval:ranking:{cache_key}")
        return json.loads(raw) if raw is not None else None

    async def set_ranking(self, cache_key: str, ranking: CachedRanking) -> None:
        await self._redis.set(
            f"retrieval:ranking:{cache_key}", json.dumps(ranking), ex=self._ttl_seconds
        )

    async def get_query_vector(
        self, embedding_version_id: UUID, query_text_hash: str
    ) -> list[float] | None:
        raw = await self._redis.get(f"retrieval:qvec:{embedding_version_id}:{query_text_hash}")
        return list(json.loads(raw)) if raw is not None else None

    async def set_query_vector(
        self, embedding_version_id: UUID, query_text_hash: str, vector: list[float]
    ) -> None:
        await self._redis.set(
            f"retrieval:qvec:{embedding_version_id}:{query_text_hash}",
            json.dumps(vector),
            ex=self._ttl_seconds,
        )
