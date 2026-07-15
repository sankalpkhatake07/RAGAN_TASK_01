"""End-to-end workflow orchestration against the real HTTP API, a real
Postgres (every migration applied), and a real Redis (rate limiting) —
no mocks (CODING_STANDARDS.md §8).

The graph's `hybrid_retrieval` node calls the real `RetrieveContextUseCase`
against an empty Qdrant/no embedded chunks (seeding OCR/chunking/
embedding end-to-end is out of scope for this module's own test suite —
`test_retrieval_api.py` already covers that pipeline) — retrieval
legitimately returns zero results, so every execution here is expected
to complete `degraded` (a real, correctly-handled zero-recall run) or
`completed` with zero citations, never crash.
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


async def _seed_active_generation_model(app_client, admin_headers) -> None:  # noqa: ANN001
    """Registers and promotes one `ModelVersion` to `active` with the
    `generation` capability tag (`GENERATION_CAPABILITY_TAG`), so the
    `llm_router` node's `ResolveActiveModelForCapabilityUseCase` call has
    a real candidate to resolve instead of always taking the
    `NoActiveModelForCapabilityError` graceful-degrade branch."""

    model_response = await app_client.post(
        "/api/v1/admin/models",
        json={
            "name": f"workflow-test-model-{uuid4()}",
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

    canary = await app_client.put(
        f"/api/v1/admin/models/{model_id}/versions/{version_id}/promote",
        json={"target_status": "canary"},
        headers=admin_headers,
    )
    assert canary.status_code == 200

    active = await app_client.put(
        f"/api/v1/admin/models/{model_id}/versions/{version_id}/promote",
        json={"target_status": "active"},
        headers=admin_headers,
    )
    assert active.status_code == 200


async def test_execute_workflow_completes_degraded_with_no_seeded_content(
    app_client,
    platform_admin_headers,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    await _seed_active_generation_model(app_client, platform_admin_headers)
    headers = await _register_and_login(app_client, "workflow-execute@example.com")

    response = await app_client.post(
        "/api/v1/workflow/executions",
        json={"question": "What is gravity?"},
        headers=headers,
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["execution"]["status"] in ("completed", "degraded")
    assert data["execution"]["question"] == "What is gravity?"
    assert data["execution"]["completed_nodes"][0] == "question_received"
    assert data["execution"]["completed_at"] is not None
    assert data["citations"] == []


async def test_get_workflow_execution_returns_the_persisted_result(
    app_client,
    platform_admin_headers,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    await _seed_active_generation_model(app_client, platform_admin_headers)
    headers = await _register_and_login(app_client, "workflow-get@example.com")

    create_response = await app_client.post(
        "/api/v1/workflow/executions", json={"question": "What is energy?"}, headers=headers
    )
    execution_id = create_response.json()["data"]["execution"]["id"]

    response = await app_client.get(f"/api/v1/workflow/executions/{execution_id}", headers=headers)

    assert response.status_code == 200
    assert response.json()["data"]["execution"]["id"] == execution_id


async def test_get_workflow_execution_owned_by_another_user_returns_not_found(
    app_client,
    platform_admin_headers,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    await _seed_active_generation_model(app_client, platform_admin_headers)
    owner_headers = await _register_and_login(app_client, "workflow-owner@example.com")
    create_response = await app_client.post(
        "/api/v1/workflow/executions", json={"question": "What is momentum?"}, headers=owner_headers
    )
    execution_id = create_response.json()["data"]["execution"]["id"]

    attacker_headers = await _register_and_login(app_client, "workflow-attacker@example.com")
    response = await app_client.get(
        f"/api/v1/workflow/executions/{execution_id}", headers=attacker_headers
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "WORKFLOW_EXECUTION_NOT_FOUND"


async def test_list_workflow_executions_returns_only_the_callers_executions(
    app_client,
    platform_admin_headers,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    await _seed_active_generation_model(app_client, platform_admin_headers)
    headers = await _register_and_login(app_client, "workflow-list@example.com")
    other_headers = await _register_and_login(app_client, "workflow-list-other@example.com")

    await app_client.post("/api/v1/workflow/executions", json={"question": "mine"}, headers=headers)
    await app_client.post(
        "/api/v1/workflow/executions", json={"question": "not mine"}, headers=other_headers
    )

    response = await app_client.get("/api/v1/workflow/executions", headers=headers)

    assert response.status_code == 200
    questions = [e["question"] for e in response.json()["data"]]
    assert questions == ["mine"]


async def test_get_execution_trace_returns_every_node_step(
    app_client,
    platform_admin_headers,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    await _seed_active_generation_model(app_client, platform_admin_headers)
    headers = await _register_and_login(app_client, "workflow-trace@example.com")

    create_response = await app_client.post(
        "/api/v1/workflow/executions",
        json={"question": "What is a circuit diagram?"},
        headers=headers,
    )
    execution_id = create_response.json()["data"]["execution"]["id"]

    response = await app_client.get(
        f"/api/v1/workflow/executions/{execution_id}/trace", headers=headers
    )

    assert response.status_code == 200
    steps = response.json()["data"]["steps"]
    assert len(steps) >= 1
    assert steps[0]["node_name"] == "question_received"


async def test_cancel_workflow_execution_of_a_terminal_execution_is_rejected(
    app_client,
    platform_admin_headers,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    await _seed_active_generation_model(app_client, platform_admin_headers)
    headers = await _register_and_login(app_client, "workflow-cancel@example.com")

    create_response = await app_client.post(
        "/api/v1/workflow/executions", json={"question": "What is light?"}, headers=headers
    )
    execution_id = create_response.json()["data"]["execution"]["id"]

    # The execution already ran to completion synchronously (this
    # milestone has no async worker), so cancelling a terminal execution
    # is correctly rejected — verifies the not-cancellable error path.
    response = await app_client.delete(
        f"/api/v1/workflow/executions/{execution_id}", headers=headers
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "WORKFLOW_EXECUTION_NOT_CANCELLABLE"


async def test_resume_workflow_execution_reruns_a_degraded_execution(
    app_client,
    platform_admin_headers,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    await _seed_active_generation_model(app_client, platform_admin_headers)
    headers = await _register_and_login(app_client, "workflow-resume@example.com")

    create_response = await app_client.post(
        "/api/v1/workflow/executions", json={"question": "What is a wave?"}, headers=headers
    )
    detail = create_response.json()["data"]
    execution_id = detail["execution"]["id"]

    if detail["execution"]["status"] not in ("failed", "degraded"):
        # No seeded content means retrieval returns zero results, which
        # the `re_ranking` confidence gate should mark degraded; guard
        # this assumption explicitly rather than silently skipping.
        assert detail["execution"]["status"] == "degraded"

    response = await app_client.post(
        f"/api/v1/workflow/executions/{execution_id}/resume", headers=headers
    )

    assert response.status_code == 200
    assert response.json()["data"]["execution"]["status"] in ("completed", "degraded")


async def test_resume_workflow_execution_not_found_returns_404(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    headers = await _register_and_login(app_client, "workflow-resume-404@example.com")

    response = await app_client.post(
        f"/api/v1/workflow/executions/{uuid4()}/resume", headers=headers
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "WORKFLOW_EXECUTION_NOT_FOUND"


async def test_execute_workflow_requires_authentication(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    response = await app_client.post(
        "/api/v1/workflow/executions", json={"question": "What is gravity?"}
    )

    assert response.status_code == 401
