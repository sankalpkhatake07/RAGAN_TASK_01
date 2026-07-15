"""Integration tests for the health/readiness endpoints against real dependencies."""

from httpx import AsyncClient


async def test_liveness_returns_200_without_touching_dependencies(
    app_client: AsyncClient,
) -> None:
    response = await app_client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "alive"


async def test_readiness_reports_all_dependencies_up(app_client: AsyncClient) -> None:
    response = await app_client.get("/api/v1/health/ready")
    body = response.json()

    assert response.status_code == 200
    assert body["status"] == "up"
    dependency_names = {dependency["name"] for dependency in body["dependencies"]}
    assert dependency_names == {"postgresql", "redis", "qdrant"}
    assert all(dependency["status"] == "up" for dependency in body["dependencies"])


async def test_readiness_response_includes_correlation_headers(app_client: AsyncClient) -> None:
    response = await app_client.get("/api/v1/health/ready")
    assert "X-Correlation-Id" in response.headers
    assert "X-Request-Id" in response.headers
