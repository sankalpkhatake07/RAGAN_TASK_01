"""Integration test proving the rate-limit middleware actually rejects excess traffic."""

import os

from httpx import AsyncClient


async def test_rate_limit_headers_present_on_every_response(app_client: AsyncClient) -> None:
    response = await app_client.get("/api/v1/health/live")
    assert "X-RateLimit-Limit" in response.headers
    assert "X-RateLimit-Remaining" in response.headers


async def test_rate_limit_eventually_rejects_excess_requests(app_client: AsyncClient) -> None:
    max_requests = int(os.environ.get("RATE_LIMIT_DEFAULT_MAX_REQUESTS", "100"))

    statuses = [
        (await app_client.get("/api/v1/health/live")).status_code for _ in range(max_requests + 5)
    ]

    assert 429 in statuses
