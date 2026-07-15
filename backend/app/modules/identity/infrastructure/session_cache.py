"""Redis-backed `SessionRevocationCachePort` adapter (DATABASE.md §10:
`auth:session:{session_id}:revoked`)."""

from datetime import timedelta
from uuid import UUID

from redis.asyncio import Redis

from app.modules.identity.domain.ports.session_cache import SessionRevocationCachePort


def _key(session_id: UUID) -> str:
    return f"auth:session:{session_id}:revoked"


class RedisSessionRevocationCache(SessionRevocationCachePort):
    def __init__(self, redis_client: Redis) -> None:
        self._redis = redis_client

    async def deny(self, session_id: UUID, *, ttl: timedelta) -> None:
        await self._redis.set(_key(session_id), "1", ex=int(ttl.total_seconds()))

    async def is_denied(self, session_id: UUID) -> bool:
        return bool(await self._redis.exists(_key(session_id)))
