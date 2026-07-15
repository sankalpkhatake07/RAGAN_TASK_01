"""Unit tests for `InMemorySlidingWindowRateLimiter`.

Verifies genuine sliding-window behavior — allow up to the threshold,
reject beyond it, and recover as the window slides — since this is a real
adapter, not a stub (see module docstring rationale).
"""

import asyncio

from app.infrastructure.ratelimit.in_memory_rate_limiter import (
    InMemorySlidingWindowRateLimiter,
)


async def test_allows_requests_within_the_limit() -> None:
    limiter = InMemorySlidingWindowRateLimiter(max_requests=3, window_seconds=60)

    results = [await limiter.check("client-a") for _ in range(3)]

    assert all(result.allowed for result in results)
    assert results[-1].remaining == 0


async def test_rejects_requests_beyond_the_limit() -> None:
    limiter = InMemorySlidingWindowRateLimiter(max_requests=2, window_seconds=60)

    await limiter.check("client-b")
    await limiter.check("client-b")
    third = await limiter.check("client-b")

    assert third.allowed is False
    assert third.remaining == 0


async def test_keys_are_tracked_independently() -> None:
    limiter = InMemorySlidingWindowRateLimiter(max_requests=1, window_seconds=60)

    first_client = await limiter.check("client-c")
    second_client = await limiter.check("client-d")

    assert first_client.allowed is True
    assert second_client.allowed is True


async def test_window_expiry_allows_new_requests() -> None:
    limiter = InMemorySlidingWindowRateLimiter(max_requests=1, window_seconds=0)

    first = await limiter.check("client-e")
    await asyncio.sleep(0.01)
    second = await limiter.check("client-e")

    assert first.allowed is True
    assert second.allowed is True


async def test_per_call_override_takes_precedence_over_default() -> None:
    limiter = InMemorySlidingWindowRateLimiter(max_requests=1, window_seconds=60)

    result = await limiter.check("client-f", max_requests=5, window_seconds=60)

    assert result.limit == 5
