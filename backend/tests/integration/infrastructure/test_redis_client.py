"""Integration test for the Redis connection layer against a real Redis."""

from app.core.config import get_settings
from app.infrastructure.cache.redis_client import create_redis_client, ping_redis


async def test_redis_client_pings_and_round_trips_a_value(_configured_settings: None) -> None:
    settings = get_settings()
    client = create_redis_client(settings)

    assert await ping_redis(client) is True

    await client.set("integration-test-key", "integration-test-value", ex=30)
    assert await client.get("integration-test-key") == "integration-test-value"

    await client.aclose()
