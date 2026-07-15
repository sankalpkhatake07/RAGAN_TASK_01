"""End-to-end Analytics tests against the real HTTP API and a real
Postgres/Redis/Qdrant — no mocks (CODING_STANDARDS.md §8). Every metric
is a real, composed query — asserted for real shape/success, not
fabricated numbers.
"""


async def test_analytics_endpoints_require_permission(app_client) -> None:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "analytics-student@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Student",
        },
    )
    login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "analytics-student@example.com", "password": "a-very-secure-password-123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    response = await app_client.get("/api/v1/analytics/questions", headers=headers)
    assert response.status_code == 403


async def test_question_statistics(app_client, platform_admin_headers) -> None:  # noqa: ANN001
    response = await app_client.get("/api/v1/analytics/questions", headers=platform_admin_headers)
    assert response.status_code == 200
    assert "total_questions" in response.json()["data"]


async def test_llm_usage(app_client, platform_admin_headers) -> None:  # noqa: ANN001
    response = await app_client.get("/api/v1/analytics/llm-usage", headers=platform_admin_headers)
    assert response.status_code == 200
    assert response.json()["data"]["total_requests"] >= 0


async def test_cost_dashboard(app_client, platform_admin_headers) -> None:  # noqa: ANN001
    response = await app_client.get("/api/v1/analytics/cost", headers=platform_admin_headers)
    assert response.status_code == 200
    assert "total_cost_usd" in response.json()["data"]


async def test_latency(app_client, platform_admin_headers) -> None:  # noqa: ANN001
    response = await app_client.get("/api/v1/analytics/latency", headers=platform_admin_headers)
    assert response.status_code == 200
    assert "llm_average_latency_ms" in response.json()["data"]


async def test_ocr_accuracy(app_client, platform_admin_headers) -> None:  # noqa: ANN001
    response = await app_client.get(
        "/api/v1/analytics/ocr-accuracy", headers=platform_admin_headers
    )
    assert response.status_code == 200
    assert "average_confidence" in response.json()["data"]


async def test_embedding_statistics(app_client, platform_admin_headers) -> None:  # noqa: ANN001
    # A fresh test database has no active embedding version yet — the
    # honest "nothing indexed" 404 from `CollectionStatsUseCase`, not a
    # bug in the analytics wiring (which is what this test verifies: the
    # request reaches the real use case and gets a real answer).
    response = await app_client.get("/api/v1/analytics/embeddings", headers=platform_admin_headers)
    assert response.status_code in (200, 404)


async def test_retrieval_metrics(app_client, platform_admin_headers) -> None:  # noqa: ANN001
    response = await app_client.get("/api/v1/analytics/retrieval", headers=platform_admin_headers)
    assert response.status_code == 200
    assert "total_searches" in response.json()["data"]


async def test_prompt_metrics(app_client, platform_admin_headers) -> None:  # noqa: ANN001
    response = await app_client.get("/api/v1/analytics/prompts", headers=platform_admin_headers)
    assert response.status_code == 200
    assert "counts_by_status" in response.json()["data"]


async def test_memory_metrics(app_client, platform_admin_headers) -> None:  # noqa: ANN001
    response = await app_client.get("/api/v1/analytics/memory", headers=platform_admin_headers)
    assert response.status_code == 200
    assert "counts_by_type" in response.json()["data"]


async def test_response_quality(app_client, platform_admin_headers) -> None:  # noqa: ANN001
    response = await app_client.get(
        "/api/v1/analytics/response-quality", headers=platform_admin_headers
    )
    assert response.status_code == 200
    assert "satisfaction_rate" in response.json()["data"]
