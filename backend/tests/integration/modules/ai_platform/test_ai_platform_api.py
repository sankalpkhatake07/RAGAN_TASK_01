"""End-to-end AI Platform (Model/Prompt Registry) flows against the real
HTTP API and a real Postgres (with every migration applied) — no mocks
(CODING_STANDARDS.md §8).
"""


async def test_register_and_promote_model_version_end_to_end(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    model_response = await app_client.post(
        "/api/v1/admin/models",
        json={"name": "gpt-4o", "provider": "openai", "capability_tags": ["math"]},
        headers=platform_admin_headers,
    )
    assert model_response.status_code == 201
    model_id = model_response.json()["data"]["id"]

    version_response = await app_client.post(
        f"/api/v1/admin/models/{model_id}/versions",
        json={"version_label": "v1", "cost_per_1k_tokens": "0.005"},
        headers=platform_admin_headers,
    )
    assert version_response.status_code == 201
    version = version_response.json()["data"]
    assert version["status"] == "shadow"
    version_id = version["id"]

    promote_response = await app_client.put(
        f"/api/v1/admin/models/{model_id}/versions/{version_id}/promote",
        json={"target_status": "canary"},
        headers=platform_admin_headers,
    )
    assert promote_response.status_code == 200
    assert promote_response.json()["data"]["status"] == "canary"

    illegal_promote = await app_client.put(
        f"/api/v1/admin/models/{model_id}/versions/{version_id}/promote",
        json={"target_status": "shadow"},
        headers=platform_admin_headers,
    )
    assert illegal_promote.status_code == 409
    assert illegal_promote.json()["error"]["code"] == "ILLEGAL_ROLLOUT_TRANSITION"

    list_response = await app_client.get(
        f"/api/v1/admin/models/{model_id}/versions", headers=platform_admin_headers
    )
    assert list_response.status_code == 200
    assert len(list_response.json()["data"]) == 1


async def test_register_model_rejects_duplicate_name_and_provider(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    payload = {"name": "claude-3", "provider": "anthropic"}
    first = await app_client.post(
        "/api/v1/admin/models", json=payload, headers=platform_admin_headers
    )
    assert first.status_code == 201

    second = await app_client.post(
        "/api/v1/admin/models", json=payload, headers=platform_admin_headers
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "MODEL_ALREADY_REGISTERED"


async def test_model_admin_endpoints_require_permission(app_client) -> None:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "student-ai-platform@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Student",
        },
    )
    login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "student-ai-platform@example.com", "password": "a-very-secure-password-123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    response = await app_client.get("/api/v1/admin/models", headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "INSUFFICIENT_PERMISSION"


async def test_prompt_version_promotion_enforces_single_active_per_template(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    template_response = await app_client.post(
        "/api/v1/admin/prompts",
        json={"key": "rag_grounding", "description": "Grounding template"},
        headers=platform_admin_headers,
    )
    assert template_response.status_code == 201
    template_id = template_response.json()["data"]["id"]

    async def _register_version(label: str) -> str:
        response = await app_client.post(
            f"/api/v1/admin/prompts/{template_id}/versions",
            json={"version_label": label, "body": "Answer using only the provided context."},
            headers=platform_admin_headers,
        )
        assert response.status_code == 201
        version_id: str = response.json()["data"]["id"]
        return version_id

    async def _promote(version_id: str, target_status: str) -> object:
        return await app_client.put(
            f"/api/v1/admin/prompts/{template_id}/versions/{version_id}/promote",
            json={"target_status": target_status},
            headers=platform_admin_headers,
        )

    async def _approve(version_id: str) -> object:
        return await app_client.put(
            f"/api/v1/admin/prompts/{template_id}/versions/{version_id}/approve",
            headers=platform_admin_headers,
        )

    version_one = await _register_version("v1")
    version_two = await _register_version("v2")

    await _promote(version_one, "canary")
    approve_one = await _approve(version_one)
    assert approve_one.status_code == 200
    first_active = await _promote(version_one, "active")
    assert first_active.status_code == 200

    await _promote(version_two, "canary")
    await _approve(version_two)
    conflicting_active = await _promote(version_two, "active")
    assert conflicting_active.status_code == 409
    assert conflicting_active.json()["error"]["code"] == "PROMPT_VERSION_ALREADY_ACTIVE"

    await _promote(version_one, "deprecated")
    now_allowed = await _promote(version_two, "active")
    assert now_allowed.status_code == 200


async def test_promote_prompt_version_to_active_requires_approval(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    template_response = await app_client.post(
        "/api/v1/admin/prompts",
        json={"key": "needs_approval", "description": "x"},
        headers=platform_admin_headers,
    )
    template_id = template_response.json()["data"]["id"]

    version_response = await app_client.post(
        f"/api/v1/admin/prompts/{template_id}/versions",
        json={"version_label": "v1", "body": "Answer the question."},
        headers=platform_admin_headers,
    )
    version_id = version_response.json()["data"]["id"]

    await app_client.put(
        f"/api/v1/admin/prompts/{template_id}/versions/{version_id}/promote",
        json={"target_status": "canary"},
        headers=platform_admin_headers,
    )
    unapproved = await app_client.put(
        f"/api/v1/admin/prompts/{template_id}/versions/{version_id}/promote",
        json={"target_status": "active"},
        headers=platform_admin_headers,
    )
    assert unapproved.status_code == 409
    assert unapproved.json()["error"]["code"] == "PROMPT_VERSION_NOT_APPROVED"


async def test_prompt_version_variables_are_validated_at_registration(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    template_response = await app_client.post(
        "/api/v1/admin/prompts",
        json={"key": "variable_validation", "description": "x"},
        headers=platform_admin_headers,
    )
    template_id = template_response.json()["data"]["id"]

    bad_syntax = await app_client.post(
        f"/api/v1/admin/prompts/{template_id}/versions",
        json={"version_label": "v1", "body": "Hello {{ name"},
        headers=platform_admin_headers,
    )
    assert bad_syntax.status_code == 422
    assert bad_syntax.json()["error"]["code"] == "INVALID_PROMPT_TEMPLATE_SYNTAX"

    undeclared = await app_client.post(
        f"/api/v1/admin/prompts/{template_id}/versions",
        json={"version_label": "v2", "body": "Hello {{ name }}, {{ typo }}"},
        headers=platform_admin_headers,
    )
    assert undeclared.status_code == 422
    assert undeclared.json()["error"]["code"] == "UNDECLARED_TEMPLATE_VARIABLE"

    ok = await app_client.post(
        f"/api/v1/admin/prompts/{template_id}/versions",
        json={
            "version_label": "v3",
            "body": "Hello {{ name }}",
            "variables": [{"name": "name", "is_required": True}],
        },
        headers=platform_admin_headers,
    )
    assert ok.status_code == 201


async def test_preview_prompt_version_renders_and_reports_missing_required(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    template_response = await app_client.post(
        "/api/v1/admin/prompts",
        json={"key": "preview_test", "description": "x"},
        headers=platform_admin_headers,
    )
    template_id = template_response.json()["data"]["id"]

    version_response = await app_client.post(
        f"/api/v1/admin/prompts/{template_id}/versions",
        json={
            "version_label": "v1",
            "body": "Hello {{ name }}",
            "variables": [{"name": "name", "is_required": True}],
        },
        headers=platform_admin_headers,
    )
    version_id = version_response.json()["data"]["id"]

    rendered = await app_client.post(
        f"/api/v1/admin/prompts/{template_id}/versions/{version_id}/preview",
        json={"variables": {"name": "World"}},
        headers=platform_admin_headers,
    )
    assert rendered.status_code == 200
    assert rendered.json()["data"]["text"] == "Hello World"

    missing = await app_client.post(
        f"/api/v1/admin/prompts/{template_id}/versions/{version_id}/preview",
        json={"variables": {}},
        headers=platform_admin_headers,
    )
    assert missing.status_code == 200
    assert missing.json()["data"]["missing_required"] == ["name"]


async def test_diff_and_history_and_rollback_end_to_end(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    template_response = await app_client.post(
        "/api/v1/admin/prompts",
        json={"key": "rollback_test", "description": "x"},
        headers=platform_admin_headers,
    )
    template_id = template_response.json()["data"]["id"]

    async def _register(label: str, body: str) -> str:
        response = await app_client.post(
            f"/api/v1/admin/prompts/{template_id}/versions",
            json={"version_label": label, "body": body},
            headers=platform_admin_headers,
        )
        version_id: str = response.json()["data"]["id"]
        return version_id

    async def _activate(version_id: str) -> None:
        await app_client.put(
            f"/api/v1/admin/prompts/{template_id}/versions/{version_id}/promote",
            json={"target_status": "canary"},
            headers=platform_admin_headers,
        )
        await app_client.put(
            f"/api/v1/admin/prompts/{template_id}/versions/{version_id}/approve",
            headers=platform_admin_headers,
        )
        result = await app_client.put(
            f"/api/v1/admin/prompts/{template_id}/versions/{version_id}/promote",
            json={"target_status": "active"},
            headers=platform_admin_headers,
        )
        assert result.status_code == 200

    version_one = await _register("v1", "Answer briefly.")
    version_two = await _register("v2", "Answer in detail.")

    diff = await app_client.get(
        f"/api/v1/admin/prompts/{template_id}/versions/{version_two}/diff",
        params={"against": version_one},
        headers=platform_admin_headers,
    )
    assert diff.status_code == 200
    assert "briefly" in diff.json()["data"]["diff"]
    assert "detail" in diff.json()["data"]["diff"]

    await _activate(version_one)
    await app_client.put(
        f"/api/v1/admin/prompts/{template_id}/versions/{version_one}/promote",
        json={"target_status": "deprecated"},
        headers=platform_admin_headers,
    )
    await _activate(version_two)

    rollback = await app_client.post(
        f"/api/v1/admin/prompts/{template_id}/versions/{version_one}/rollback",
        headers=platform_admin_headers,
    )
    assert rollback.status_code == 200
    assert rollback.json()["data"]["status"] == "active"

    history = await app_client.get(
        f"/api/v1/admin/prompts/{template_id}/history", headers=platform_admin_headers
    )
    assert history.status_code == 200
    actions = [entry["action"] for entry in history.json()["data"]]
    assert "ai_platform.prompt_version_rolled_back" in actions


async def test_update_and_delete_prompt_template(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    template_response = await app_client.post(
        "/api/v1/admin/prompts",
        json={"key": "update_delete_test", "description": "original"},
        headers=platform_admin_headers,
    )
    template_id = template_response.json()["data"]["id"]

    updated = await app_client.put(
        f"/api/v1/admin/prompts/{template_id}",
        json={"description": "updated description", "category": "summarization"},
        headers=platform_admin_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["description"] == "updated description"
    assert updated.json()["data"]["category"] == "summarization"

    deleted = await app_client.delete(
        f"/api/v1/admin/prompts/{template_id}", headers=platform_admin_headers
    )
    assert deleted.status_code == 204

    versions = await app_client.get(
        f"/api/v1/admin/prompts/{template_id}/versions", headers=platform_admin_headers
    )
    assert versions.status_code == 404


async def test_approve_and_reject_require_prompt_approve_permission(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    template_response = await app_client.post(
        "/api/v1/admin/prompts",
        json={"key": "approval_permission_test", "description": "x"},
        headers=platform_admin_headers,
    )
    template_id = template_response.json()["data"]["id"]
    version_response = await app_client.post(
        f"/api/v1/admin/prompts/{template_id}/versions",
        json={"version_label": "v1", "body": "Answer the question."},
        headers=platform_admin_headers,
    )
    version_id = version_response.json()["data"]["id"]

    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "approval-perm-student@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Student",
        },
    )
    login = await app_client.post(
        "/api/v1/auth/login",
        json={
            "email": "approval-perm-student@example.com",
            "password": "a-very-secure-password-123",
        },
    )
    student_headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    response = await app_client.put(
        f"/api/v1/admin/prompts/{template_id}/versions/{version_id}/approve",
        headers=student_headers,
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "INSUFFICIENT_PERMISSION"
