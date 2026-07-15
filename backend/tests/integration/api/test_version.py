"""Integration test for the version endpoint."""

from httpx import AsyncClient


async def test_version_endpoint_reports_configured_values(app_client: AsyncClient) -> None:
    response = await app_client.get("/api/v1/version")
    body = response.json()

    assert response.status_code == 200
    assert body["app_name"] == "study-matrix-backend"
    assert body["environment"] == "local"
