"""End-to-end Feature Flags flows against the real HTTP API, a real
Postgres (with every migration applied), and real Redis — no mocks
(CODING_STANDARDS.md §8).
"""

from app.core.config import get_settings
from app.infrastructure.cache.redis_client import create_redis_client
from app.infrastructure.db.session import create_engine, create_session_factory
from app.modules.feature_flags.domain.entities import FeatureFlag
from app.modules.feature_flags.infrastructure.redis_feature_flag_adapter import (
    RedisFeatureFlagAdapter,
)
from app.modules.feature_flags.infrastructure.unit_of_work import FeatureFlagsUnitOfWork


async def test_upsert_flag_then_set_and_remove_assignment(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    upsert_response = await app_client.put(
        "/api/v1/admin/flags/rag.reranker_v2",
        json={"description": "Cross-encoder re-ranker v2 rollout", "default_enabled": False},
        headers=platform_admin_headers,
    )
    assert upsert_response.status_code == 200
    flag = upsert_response.json()["data"]
    assert flag["key"] == "rag.reranker_v2"
    assert flag["default_enabled"] is False
    assert flag["assignments"] == []

    assignment_response = await app_client.put(
        "/api/v1/admin/flags/rag.reranker_v2/assignments/tenant-123",
        json={"enabled": True},
        headers=platform_admin_headers,
    )
    assert assignment_response.status_code == 200
    assignments = assignment_response.json()["data"]["assignments"]
    assert assignments == [{"targeting_key": "tenant-123", "enabled": True}]

    get_response = await app_client.get(
        "/api/v1/admin/flags/rag.reranker_v2", headers=platform_admin_headers
    )
    assert get_response.status_code == 200
    assert get_response.json()["data"]["assignments"] == [
        {"targeting_key": "tenant-123", "enabled": True}
    ]

    remove_response = await app_client.delete(
        "/api/v1/admin/flags/rag.reranker_v2/assignments/tenant-123",
        headers=platform_admin_headers,
    )
    assert remove_response.status_code == 200
    assert remove_response.json()["data"]["assignments"] == []


async def test_get_unknown_flag_returns_404(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    response = await app_client.get(
        "/api/v1/admin/flags/does-not-exist", headers=platform_admin_headers
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "FEATURE_FLAG_NOT_FOUND"


async def test_flag_admin_endpoints_require_permission(app_client) -> None:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "student-feature-flags@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Student",
        },
    )
    login = await app_client.post(
        "/api/v1/auth/login",
        json={
            "email": "student-feature-flags@example.com",
            "password": "a-very-secure-password-123",
        },
    )
    headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    response = await app_client.get("/api/v1/admin/flags", headers=headers)
    assert response.status_code == 403


async def test_redis_adapter_caches_then_invalidates_on_write(
    _migrated_database: None,
) -> None:
    """Exercises `RedisFeatureFlagAdapter` directly against real Redis and
    Postgres (CODING_STANDARDS.md §8) — proves a cache miss populates
    Redis, a subsequent hit skips the database, and an explicit
    `invalidate()` (the call every admin mutation makes) is visible on the
    very next evaluation rather than waiting out the 30s TTL.
    """

    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    redis_client = create_redis_client(settings)
    adapter = RedisFeatureFlagAdapter(redis_client, session_factory, cache_ttl_seconds=30)

    flag_key = "ai_platform.new_provider_canary"

    # Unknown flag: falls back to the caller-supplied default, and the
    # negative result is itself cached (cache-stampede protection).
    assert await adapter.is_enabled(flag_key, default=False) is False

    async with FeatureFlagsUnitOfWork(session_factory) as uow:
        await uow.flags.add(FeatureFlag(key=flag_key, description="x", default_enabled=False))
        await uow.commit()

    # The prior "not found" result is still cached (within its 30s TTL),
    # so this read would otherwise keep returning the caller's default
    # rather than the newly created flag's real value — invalidating is
    # exactly what `UpsertFeatureFlagUseCase` does after every write, so
    # this mirrors the real admin-write flow rather than waiting out
    # the TTL in a test.
    await adapter.invalidate(flag_key)

    # Now a genuine cache miss: reads through to Postgres and caches the
    # real flag definition.
    assert await adapter.is_enabled(flag_key, default=True) is False
    cached_raw = await redis_client.get(f"flag:{flag_key}")
    assert cached_raw is not None

    # A direct DB update alone must NOT be visible yet — the cache is
    # still serving the stale value (proves the adapter reads Redis first,
    # not the database, on a cache hit).
    async with FeatureFlagsUnitOfWork(session_factory) as uow:
        flag = await uow.flags.get_by_key(flag_key)
        assert flag is not None
        flag.update_default(True)
        await uow.flags.save(flag)
        await uow.commit()
    assert await adapter.is_enabled(flag_key, default=False) is False

    # Explicit invalidation (what every admin mutation performs) makes the
    # new value visible on the very next evaluation.
    await adapter.invalidate(flag_key)
    assert await adapter.is_enabled(flag_key, default=False) is True

    await redis_client.aclose()
    await engine.dispose()
