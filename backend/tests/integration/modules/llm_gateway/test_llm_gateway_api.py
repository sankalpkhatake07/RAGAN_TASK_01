"""End-to-end LLM Gateway tests against the real HTTP API, a real
Postgres (every migration applied), and a real Redis — no mocks
(CODING_STANDARDS.md §8).

No provider API keys are configured in this sandbox (`design
explanation`'s honest scope note — no live provider can be reached
here), so `/generate` against a real, seeded, active model version is
expected to exhaust every candidate and surface `503
ALL_PROVIDERS_UNAVAILABLE` — the real, correctly-handled "every
provider unreachable" scenario, not a mocked success.
"""

from uuid import uuid4


async def _register_and_login(app_client, email: str) -> dict[str, str]:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-very-secure-password-123", "display_name": "Student"},
    )
    login = await app_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "a-very-secure-password-123"}
    )
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


async def _seed_active_generation_model(app_client, admin_headers) -> str:  # noqa: ANN001
    model_response = await app_client.post(
        "/api/v1/admin/models",
        json={
            "name": f"llm-gateway-test-model-{uuid4()}",
            "provider": "openai",
            "capability_tags": ["generation"],
        },
        headers=admin_headers,
    )
    assert model_response.status_code == 201
    model_id = model_response.json()["data"]["id"]

    version_response = await app_client.post(
        f"/api/v1/admin/models/{model_id}/versions",
        json={"version_label": "v1", "cost_per_1k_tokens": "0.005"},
        headers=admin_headers,
    )
    assert version_response.status_code == 201
    version_id = version_response.json()["data"]["id"]

    await app_client.put(
        f"/api/v1/admin/models/{model_id}/versions/{version_id}/promote",
        json={"target_status": "canary"},
        headers=admin_headers,
    )
    active = await app_client.put(
        f"/api/v1/admin/models/{model_id}/versions/{version_id}/promote",
        json={"target_status": "active"},
        headers=admin_headers,
    )
    assert active.status_code == 200
    return version_id


async def test_generate_returns_503_when_every_provider_is_unreachable(
    app_client,
    platform_admin_headers,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    await _seed_active_generation_model(app_client, platform_admin_headers)
    headers = await _register_and_login(app_client, "llm-gateway-generate@example.com")

    response = await app_client.post(
        "/api/v1/llm-gateway/generate",
        json={"messages": [{"role": "user", "content": "What is gravity?"}]},
        headers=headers,
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ALL_PROVIDERS_UNAVAILABLE"


async def test_generate_requires_authentication(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    response = await app_client.post(
        "/api/v1/llm-gateway/generate",
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 401


async def test_stats_and_requests_require_view_any_permission(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    headers = await _register_and_login(app_client, "llm-gateway-stats@example.com")

    stats_response = await app_client.get("/api/v1/llm-gateway/stats", headers=headers)
    assert stats_response.status_code == 403

    requests_response = await app_client.get("/api/v1/llm-gateway/requests", headers=headers)
    assert requests_response.status_code == 403


async def test_stats_accessible_to_platform_admin(
    app_client,
    platform_admin_headers,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    response = await app_client.get("/api/v1/llm-gateway/stats", headers=platform_admin_headers)
    assert response.status_code == 200
    assert response.json()["data"]["total_requests"] >= 0
