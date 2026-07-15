"""Redis-backed `FeatureFlagPort` adapter — the first concrete
implementation of the port Milestone 1 defined but never wired
(`app.domain.ports.feature_flag_port`).

Caches the *whole flag* (default + every targeting-key assignment) under
one key, `flag:{flag_key}` (`DATABASE.md` §10), rather than one Redis key
per `(flag_key, targeting_key)` pair — a cache hit is always a single
`GET` regardless of how many cohort overrides a flag has; the targeting
key is evaluated locally against the cached payload via the same domain
`FeatureFlag.evaluate()` logic the write path uses, so there is exactly
one definition of "assignment wins over default."

Constructed once at startup (`app.core.container.build_container`) and
shared across requests, like every other `Container` singleton — so a
cache miss opens its own short-lived DB session directly from the shared
`db_session_factory` rather than depending on a per-request session.
"""

import json
from typing import TypedDict

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.ports.feature_flag_port import FeatureFlagPort
from app.modules.feature_flags.domain.entities import FeatureFlag, FlagAssignment
from app.modules.feature_flags.infrastructure.repositories import FeatureFlagRepository

_KEY_PREFIX = "flag:"


class _AssignmentPayload(TypedDict):
    targeting_key: str
    enabled: bool


class _FlagPayload(TypedDict):
    exists: bool
    default_enabled: bool
    assignments: list[_AssignmentPayload]


class RedisFeatureFlagAdapter(FeatureFlagPort):
    def __init__(
        self,
        redis_client: Redis,
        db_session_factory: async_sessionmaker[AsyncSession],
        *,
        cache_ttl_seconds: int,
    ) -> None:
        self._redis = redis_client
        self._session_factory = db_session_factory
        self._cache_ttl_seconds = cache_ttl_seconds

    async def is_enabled(
        self,
        flag_key: str,
        *,
        default: bool = False,
        targeting_key: str | None = None,
    ) -> bool:
        payload = await self._read_cached(flag_key)
        if payload is None:
            payload = await self._load_and_cache(flag_key)

        if not payload["exists"]:
            return default

        flag = FeatureFlag(
            key=flag_key,
            description="",
            default_enabled=payload["default_enabled"],
            assignments=[
                FlagAssignment(targeting_key=a["targeting_key"], enabled=a["enabled"])
                for a in payload["assignments"]
            ],
        )
        return flag.evaluate(targeting_key)

    async def invalidate(self, flag_key: str) -> None:
        await self._redis.delete(f"{_KEY_PREFIX}{flag_key}")

    async def _read_cached(self, flag_key: str) -> _FlagPayload | None:
        raw = await self._redis.get(f"{_KEY_PREFIX}{flag_key}")
        if raw is None:
            return None
        payload: _FlagPayload = json.loads(raw)
        return payload

    async def _load_and_cache(self, flag_key: str) -> _FlagPayload:
        async with self._session_factory() as session:
            repository = FeatureFlagRepository(session)
            flag = await repository.get_by_key(flag_key)

        payload: _FlagPayload
        if flag is None:
            payload = {"exists": False, "default_enabled": False, "assignments": []}
        else:
            payload = {
                "exists": True,
                "default_enabled": flag.default_enabled,
                "assignments": [
                    {"targeting_key": a.targeting_key, "enabled": a.enabled}
                    for a in flag.assignments
                ],
            }

        await self._redis.setex(
            f"{_KEY_PREFIX}{flag_key}", self._cache_ttl_seconds, json.dumps(payload)
        )
        return payload
