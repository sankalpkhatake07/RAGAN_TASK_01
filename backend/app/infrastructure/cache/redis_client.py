"""Redis client factory.

A single `redis.asyncio.Redis` connection-pool-backed client is
constructed once at startup (`app.core.container`) and shared across
requests — no code path constructs its own Redis connection.
"""

from redis.asyncio import Redis

from app.core.config import Settings


def create_redis_client(settings: Settings) -> Redis:
    """Create the process-wide Redis client from validated settings."""

    # `Redis.from_url` is typed as returning `Any` on the pinned redis-py
    # version (`redis = "^5.1.1"` resolves to 5.3.1's stubs) — the runtime
    # value is a `Redis` instance regardless; this annotation just makes
    # that explicit for callers instead of leaking `Any` outward.
    client: Redis = Redis.from_url(str(settings.redis_url), decode_responses=True)
    return client


async def ping_redis(client: Redis) -> bool:
    """Return whether Redis responds to a `PING` (used by the readiness probe)."""

    return bool(await client.ping())
