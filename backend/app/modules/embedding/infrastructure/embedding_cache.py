"""Redis-backed embedding cache (design explanation §4) — checked before
calling a provider at all, so identical chunk content recurring across
processing jobs never pays for a second provider call even before the
Postgres-level content-hash duplicate-detection check runs.
"""

import json

from redis.asyncio import Redis


class EmbeddingCache:
    def __init__(self, redis_client: Redis, *, ttl_seconds: int) -> None:
        self._redis = redis_client
        self._ttl_seconds = ttl_seconds

    def _key(self, embedding_version_id: object, content_hash: str) -> str:
        return f"embed:{embedding_version_id}:{content_hash}"

    async def get(self, embedding_version_id: object, content_hash: str) -> list[float] | None:
        raw = await self._redis.get(self._key(embedding_version_id, content_hash))
        if raw is None:
            return None
        return list(json.loads(raw))

    async def set(
        self, embedding_version_id: object, content_hash: str, vector: list[float]
    ) -> None:
        await self._redis.set(
            self._key(embedding_version_id, content_hash),
            json.dumps(vector),
            ex=self._ttl_seconds,
        )
