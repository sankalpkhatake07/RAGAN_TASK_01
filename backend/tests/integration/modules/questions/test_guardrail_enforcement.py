"""Integration regression test for the guardrail enforcement release
blocker (`docs/RELEASE_VALIDATION_REPORT.md` Phase 12): `guardrail_passed
= False` was correctly computed and persisted, but the real generated
answer was still returned to the client unchanged — a live fake-SSN test
demonstrated sensitive content being echoed back, and a fully off-topic
answer being delivered as a normal `200 answered` response.

Drives the real question/orchestration flow end to end: real Postgres,
real Prompt Registry lifecycle (register → approve → promote), real
Multi-LLM Gateway routing, and a real LLM provider (Ollama) if one is
reachable in this environment — the same honest-boundary pattern this
codebase's other integration tests already use (e.g.
`tests/integration/modules/questions/test_questions_api.py`'s own
`AllProvidersUnavailableError` acceptance) when no provider is
configured. If no provider answers, the test skips with an explicit
reason rather than asserting a fabricated result.
"""

from uuid import uuid4

import httpx
import pytest


async def _register_and_login(app_client, email: str) -> dict[str, str]:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-very-secure-password-123", "display_name": "Student"},
    )
    login = await app_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "a-very-secure-password-123"}
    )
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


async def _ensure_active_prompt(app_client, admin_headers: dict[str, str]) -> None:  # noqa: ANN001
    """`question_answering_grounding` is a fixed, hardcoded template key
    (`GenerateAnswerRequest.prompt_template_key`'s default — the real
    `/questions/ask` API gives no way to override it), and another
    integration test in this same module registers it too
    (`test_questions_api.py`'s own `_seed_active_qa_prompt`). Idempotent
    by design so both tolerate running in either order against the
    shared session-scoped Postgres container (`_migrated_database`) —
    reusing an already-active prompt is fine for both tests (neither
    asserts anything about *which* version is active), unlike the model
    below, which must not be left active for sibling tests expecting no
    provider to be routable.
    """

    existing = (await app_client.get("/api/v1/admin/prompts", headers=admin_headers)).json()["data"]
    template = next((t for t in existing if t["key"] == "question_answering_grounding"), None)
    if template is None:
        created = await app_client.post(
            "/api/v1/admin/prompts",
            headers=admin_headers,
            json={
                "key": "question_answering_grounding",
                "description": "Grounded QA prompt (guardrail regression test)",
                "category": "question_answering",
                "target_capability_tags": ["question_answering"],
            },
        )
        template_id = created.json()["data"]["id"]
    else:
        template_id = template["id"]

    versions = (
        await app_client.get(f"/api/v1/admin/prompts/{template_id}/versions", headers=admin_headers)
    ).json()["data"]
    if any(v["status"] == "active" for v in versions):
        return

    version = await app_client.post(
        f"/api/v1/admin/prompts/{template_id}/versions",
        headers=admin_headers,
        json={
            "version_label": f"guardrail-regression-{uuid4()}",
            "body": (
                "Context:\n{{context}}\n\nQuestion: {{question}}\n\n"
                "Answer concisely using only the context above."
            ),
            "variables": [
                {"name": "question", "is_required": True},
                {"name": "context", "is_required": True},
                {"name": "memory_summary", "is_required": False, "default_value": ""},
            ],
        },
    )
    version_id = version.json()["data"]["id"]
    await app_client.put(
        f"/api/v1/admin/prompts/{template_id}/versions/{version_id}/approve", headers=admin_headers
    )
    await app_client.put(
        f"/api/v1/admin/prompts/{template_id}/versions/{version_id}/promote",
        headers=admin_headers,
        json={"target_status": "canary"},
    )
    await app_client.put(
        f"/api/v1/admin/prompts/{template_id}/versions/{version_id}/promote",
        headers=admin_headers,
        json={"target_status": "active"},
    )


async def _create_and_activate_ollama_model(
    app_client,
    admin_headers: dict[str, str],  # noqa: ANN001
) -> tuple[str, str]:
    """Always creates a *fresh*, uniquely-named model — never reuses one
    another test might depend on — so the caller can cleanly deprecate
    exactly this model afterward without disturbing shared state. Returns
    `(model_id, model_version_id)`.
    """

    model = await app_client.post(
        "/api/v1/admin/models",
        headers=admin_headers,
        json={
            "name": f"ollama-guardrail-regression-{uuid4()}",
            "provider": "ollama",
            "capability_tags": ["question_answering"],
        },
    )
    model_id = model.json()["data"]["id"]

    mver = await app_client.post(
        f"/api/v1/admin/models/{model_id}/versions",
        headers=admin_headers,
        json={"version_label": "qwen2.5:0.5b", "cost_per_1k_tokens": "0.0"},
    )
    mver_id = mver.json()["data"]["id"]

    await app_client.put(
        f"/api/v1/admin/models/{model_id}/versions/{mver_id}/promote",
        headers=admin_headers,
        json={"target_status": "canary"},
    )
    await app_client.put(
        f"/api/v1/admin/models/{model_id}/versions/{mver_id}/promote",
        headers=admin_headers,
        json={"target_status": "active"},
    )
    return model_id, mver_id


async def test_guardrail_blocks_ungrounded_answer_through_real_ask_doubt_flow(
    app_client,  # noqa: ANN001
    platform_admin_headers,  # noqa: ANN001
) -> None:
    """The real, full chain: question -> retrieval (deliberately empty —
    nothing was ever indexed for this query) -> prompt resolution ->
    LLM Gateway -> real provider -> guardrail evaluation -> enforcement.

    An answer generated with **zero relevant retrieved context** is, by
    construction, near-certain to score below the grounding threshold
    (`ANSWER_GENERATION_GROUNDING_THRESHOLD`, default 0.1) regardless of
    what the model actually says — a deterministic way to exercise the
    real enforcement path with a real (small, non-deterministic) LLM.

    The model this test activates is deprecated again in a `finally`
    block: this module's other tests (`test_questions_api.py`) assert the
    *absence* of any routable provider, and share the same session-scoped
    Postgres container this test runs against — leaving an active model
    behind would make those tests' outcome depend on file execution
    order, which is exactly the class of test-isolation bug that let the
    original guardrail-enforcement release blocker ship unnoticed.
    """

    await _ensure_active_prompt(app_client, platform_admin_headers)
    model_id, mver_id = await _create_and_activate_ollama_model(app_client, platform_admin_headers)
    student_headers = await _register_and_login(app_client, "guardrail-regression@example.com")

    try:
        conversation_id = "99999999-9999-9999-9999-999999999999"
        try:
            response = await app_client.post(
                "/api/v1/questions/ask",
                headers=student_headers,
                json={
                    "conversation_id": conversation_id,
                    "question_text": (
                        "Describe, in detail, the history of the Roman Empire's "
                        "road network and its economic impact."
                    ),
                },
                timeout=120.0,
            )
        except httpx.TimeoutException:
            pytest.skip("no LLM provider reachable in this environment (request timed out)")

        if response.status_code == 503:
            pytest.skip(
                "no LLM provider reachable in this environment "
                f"({response.json()['error']['code']}) — same honest boundary "
                "test_questions_api.py's own tests accept"
            )

        assert response.status_code == 200
        body = response.json()["data"]

        # The real model call happened (we didn't skip above), so this is
        # a real generated answer being evaluated by real guardrails —
        # assert enforcement, not just detection.
        assert body["guardrail_passed"] is False
        assert body["citations"] == []
        answer_lower = body["answer_text"].lower()
        assert "insufficient" in answer_lower or "don't have enough" in answer_lower

        # Poll (history) path must show the identical, already-safe
        # content — not the raw model output re-read fresh from the
        # database.
        question_id = body["question"]["id"]
        poll = await app_client.get(f"/api/v1/questions/{question_id}", headers=student_headers)
        assert poll.status_code == 200
        polled = poll.json()["data"]
        assert polled["guardrail_passed"] is False
        assert polled["answer_text"] == body["answer_text"]
        assert polled["citations"] == []
    finally:
        await app_client.put(
            f"/api/v1/admin/models/{model_id}/versions/{mver_id}/promote",
            headers=platform_admin_headers,
            json={"target_status": "deprecated"},
        )
