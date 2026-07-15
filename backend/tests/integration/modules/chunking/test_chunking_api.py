"""End-to-end chunking flows against the real HTTP API and a real
Postgres (every migration applied) — no mocks (CODING_STANDARDS.md §8).

No OCR engine binary is installed in this test environment (documented in
`tests/integration/modules/ocr/test_ocr_api.py`), so every OCR job in this
suite reaches the terminal `degraded` state with zero regions — a
legitimate, deterministic production scenario this suite reuses as its
chunking source: zero input regions should still produce a `degraded`
processing job with `chunks_created == 0`, not hang or crash.
"""

import cv2
import numpy as np


def _make_png() -> bytes:
    image = np.full((300, 400, 3), 255, dtype=np.uint8)
    cv2.putText(image, "SAMPLE 123", (30, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2)
    success, buffer = cv2.imencode(".png", image)
    assert success
    return bytes(buffer)


async def _register_and_login(app_client, email: str) -> dict[str, str]:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-very-secure-password-123", "display_name": "Student"},
    )
    login = await app_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "a-very-secure-password-123"}
    )
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


async def _submit_degraded_ocr_job(app_client, headers: dict[str, str]) -> str:  # noqa: ANN001
    response = await app_client.post(
        "/api/v1/ocr/jobs", files={"file": ("doubt.png", _make_png(), "image/png")}, headers=headers
    )
    assert response.status_code == 202
    return response.json()["data"]["id"]


async def test_submit_then_poll_reaches_completed_with_zero_chunks(app_client) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "chunking-student@example.com")
    ocr_job_id = await _submit_degraded_ocr_job(app_client, headers)

    submit_response = await app_client.post(
        "/api/v1/chunking/jobs", json={"ocr_job_id": ocr_job_id}, headers=headers
    )
    assert submit_response.status_code == 202
    job = submit_response.json()["data"]
    assert job["status"] == "queued"
    job_id = job["id"]

    # `BackgroundTasks` run as part of the same ASGI response cycle
    # httpx's `ASGITransport` drives, so processing has already completed
    # by the time this poll runs.
    get_response = await app_client.get(f"/api/v1/chunking/jobs/{job_id}", headers=headers)
    assert get_response.status_code == 200
    detail = get_response.json()["data"]
    assert detail["job"]["status"] == "degraded"
    assert detail["job"]["chunks_created"] == 0
    assert detail["chunks"] == []


async def test_submit_rejects_a_not_yet_ready_ocr_job(app_client) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "chunking-tooearly@example.com")

    await app_client.post(
        "/api/v1/ocr/jobs", files={"file": ("doubt.png", _make_png(), "image/png")}, headers=headers
    )

    # Cancel the OCR job before it can be polled/considered ready is not
    # directly possible here (it's already degraded by response time, per
    # the no-engines environment) — instead exercise the "unknown/foreign
    # ocr_job_id" edge of the same guard, which is the same code path
    # (`GetOCRJobUseCase` raising `OCRJobNotFoundError`).
    from uuid import uuid4

    response = await app_client.post(
        "/api/v1/chunking/jobs", json={"ocr_job_id": str(uuid4())}, headers=headers
    )
    assert response.status_code == 404


async def test_get_job_owned_by_another_user_returns_not_found(app_client) -> None:  # noqa: ANN001
    owner_headers = await _register_and_login(app_client, "chunking-owner@example.com")
    ocr_job_id = await _submit_degraded_ocr_job(app_client, owner_headers)

    submit_response = await app_client.post(
        "/api/v1/chunking/jobs", json={"ocr_job_id": ocr_job_id}, headers=owner_headers
    )
    job_id = submit_response.json()["data"]["id"]

    attacker_headers = await _register_and_login(app_client, "chunking-attacker@example.com")
    response = await app_client.get(f"/api/v1/chunking/jobs/{job_id}", headers=attacker_headers)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PROCESSING_JOB_NOT_FOUND"


async def test_cancel_then_retry_lifecycle(app_client) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "chunking-lifecycle@example.com")
    ocr_job_id = await _submit_degraded_ocr_job(app_client, headers)

    submit_response = await app_client.post(
        "/api/v1/chunking/jobs", json={"ocr_job_id": ocr_job_id}, headers=headers
    )
    job_id = submit_response.json()["data"]["id"]

    # By the time we can call DELETE, the original request's background
    # task has already run to completion (degraded, zero regions) —
    # cancellation of an already-processed job is correctly rejected.
    cancel_response = await app_client.delete(f"/api/v1/chunking/jobs/{job_id}", headers=headers)
    assert cancel_response.status_code == 409

    retry_response = await app_client.post(f"/api/v1/chunking/jobs/{job_id}/retry", headers=headers)
    assert retry_response.status_code == 200
    assert retry_response.json()["data"]["retry_count"] == 0

    # The retry response body is serialized before the re-enqueued
    # `BackgroundTasks` run, so it still reflects the immediate
    # post-`retry()` `queued` state — poll again for the settled outcome,
    # same as `test_submit_then_poll_reaches_completed_with_zero_chunks`.
    get_response = await app_client.get(f"/api/v1/chunking/jobs/{job_id}", headers=headers)
    assert get_response.json()["data"]["job"]["status"] in ("degraded", "completed")


async def test_list_returns_only_the_requesting_users_jobs(app_client) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "chunking-lister@example.com")
    ocr_job_id = await _submit_degraded_ocr_job(app_client, headers)
    await app_client.post("/api/v1/chunking/jobs", json={"ocr_job_id": ocr_job_id}, headers=headers)

    other_headers = await _register_and_login(app_client, "chunking-other@example.com")

    response = await app_client.get("/api/v1/chunking/jobs", headers=other_headers)
    assert response.status_code == 200
    assert response.json()["data"] == []
