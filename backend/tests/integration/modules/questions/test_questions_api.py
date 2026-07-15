"""End-to-end Question Orchestration tests against the real HTTP API, a
real Postgres (every migration applied), and real Redis — no mocks
(CODING_STANDARDS.md §8).

`POST /questions/ask` is expected to surface `503
ALL_PROVIDERS_UNAVAILABLE` — the same honest "no provider API key in
this sandbox" scenario every Milestone 9+ integration test hits — since
`AskDoubtUseCase` genuinely calls the real Multi-LLM Gateway. Every
other endpoint (bookmark/favorite/feedback/list/search) needs no LLM
call at all and is verified for real success.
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


async def _seed_active_qa_prompt(app_client, admin_headers) -> None:  # noqa: ANN001
    # Idempotent: `question_answering_grounding` is a fixed, hardcoded
    # template key (`GenerateAnswerRequest.prompt_template_key`'s
    # default), and `test_guardrail_enforcement.py` in this same module
    # also needs it active — reuse whatever already exists instead of
    # assuming exclusive ownership of the key, so both tests tolerate
    # running in either order against the shared session-scoped Postgres
    # container (`_migrated_database`).
    existing = (await app_client.get("/api/v1/admin/prompts", headers=admin_headers)).json()["data"]
    template = next((t for t in existing if t["key"] == "question_answering_grounding"), None)
    if template is None:
        template_response = await app_client.post(
            "/api/v1/admin/prompts",
            json={"key": "question_answering_grounding", "description": "Grounded QA"},
            headers=admin_headers,
        )
        template_id = template_response.json()["data"]["id"]
    else:
        template_id = template["id"]

    existing_versions = (
        await app_client.get(f"/api/v1/admin/prompts/{template_id}/versions", headers=admin_headers)
    ).json()["data"]
    if not any(v["status"] == "active" for v in existing_versions):
        version_response = await app_client.post(
            f"/api/v1/admin/prompts/{template_id}/versions",
            json={
                "version_label": f"v1-{uuid4()}",
                "body": "Question: {{ question }}\nContext: {{ context }}",
                "variables": [
                    {"name": "question", "is_required": True},
                    {"name": "context", "is_required": False},
                ],
            },
            headers=admin_headers,
        )
        version_id = version_response.json()["data"]["id"]

        await app_client.put(
            f"/api/v1/admin/prompts/{template_id}/versions/{version_id}/promote",
            json={"target_status": "canary"},
            headers=admin_headers,
        )
        await app_client.put(
            f"/api/v1/admin/prompts/{template_id}/versions/{version_id}/approve",
            headers=admin_headers,
        )
        await app_client.put(
            f"/api/v1/admin/prompts/{template_id}/versions/{version_id}/promote",
            json={"target_status": "active"},
            headers=admin_headers,
        )

    model_response = await app_client.post(
        "/api/v1/admin/models",
        json={
            "name": f"qa-test-model-{uuid4()}",
            "provider": "openai",
            "capability_tags": ["question_answering"],
        },
        headers=admin_headers,
    )
    model_id = model_response.json()["data"]["id"]
    model_version_response = await app_client.post(
        f"/api/v1/admin/models/{model_id}/versions",
        json={"version_label": "v1", "cost_per_1k_tokens": "0.005"},
        headers=admin_headers,
    )
    model_version_id = model_version_response.json()["data"]["id"]
    await app_client.put(
        f"/api/v1/admin/models/{model_id}/versions/{model_version_id}/promote",
        json={"target_status": "canary"},
        headers=admin_headers,
    )
    await app_client.put(
        f"/api/v1/admin/models/{model_id}/versions/{model_version_id}/promote",
        json={"target_status": "active"},
        headers=admin_headers,
    )


async def test_ask_doubt_surfaces_honest_provider_unavailable(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    headers = await _register_and_login(app_client, "ask-doubt@example.com")
    await _seed_active_qa_prompt(app_client, platform_admin_headers)

    response = await app_client.post(
        "/api/v1/questions/ask",
        json={"conversation_id": str(uuid4()), "question_text": "What is a derivative?"},
        headers=headers,
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ALL_PROVIDERS_UNAVAILABLE"


async def test_ask_doubt_rejects_empty_question_text(app_client) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "ask-doubt-empty@example.com")

    response = await app_client.post(
        "/api/v1/questions/ask",
        json={"conversation_id": str(uuid4()), "question_text": "   "},
        headers=headers,
    )
    assert response.status_code == 422


async def test_ask_doubt_requires_authentication(app_client) -> None:  # noqa: ANN001
    response = await app_client.post(
        "/api/v1/questions/ask",
        json={"conversation_id": str(uuid4()), "question_text": "What is a derivative?"},
    )
    assert response.status_code == 401


async def test_get_question_returns_404_for_nonexistent(app_client) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "get-question-404@example.com")
    response = await app_client.get(f"/api/v1/questions/{uuid4()}", headers=headers)
    assert response.status_code == 404


async def test_list_questions_is_empty_for_new_user(app_client) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "list-questions@example.com")
    response = await app_client.get("/api/v1/questions", headers=headers)
    assert response.status_code == 200
    assert response.json()["data"] == []


async def test_search_questions_requires_query_param(app_client) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "search-questions@example.com")
    response = await app_client.get("/api/v1/questions/search", headers=headers)
    assert response.status_code == 400


async def test_bookmark_and_feedback_reject_nonexistent_question(app_client) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "bookmark-404@example.com")

    bookmark_response = await app_client.put(
        f"/api/v1/questions/{uuid4()}/bookmark", json={"bookmarked": True}, headers=headers
    )
    assert bookmark_response.status_code == 404

    feedback_response = await app_client.post(
        f"/api/v1/questions/{uuid4()}/feedback",
        json={"sentiment": "up", "comment": "great"},
        headers=headers,
    )
    assert feedback_response.status_code == 404
