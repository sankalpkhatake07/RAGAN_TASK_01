"""End-to-end OCR flows against the real HTTP API, a real Postgres (with
every migration applied), and the real (local-filesystem) object storage
adapter — no mocks (CODING_STANDARDS.md §8).

No OCR engine binary (PaddleOCR/EasyOCR/`tesseract-ocr`) is installed in
this test environment (a documented, deliberate scope limitation — see
this milestone's design explanation's Risks section and
`app/modules/ocr/README.md`), so every engine in the fallback chain
raises `OCREngineUnavailableError` for real here. That is itself a
legitimate production scenario (every engine disabled/unreachable) and
this suite verifies the pipeline handles it correctly end-to-end: the job
still reaches a terminal `degraded` state with an empty result rather
than hanging, crashing, or silently succeeding with fabricated output.
"""

import cv2
import numpy as np


def _make_png() -> bytes:
    image = np.full((300, 400, 3), 255, dtype=np.uint8)
    cv2.putText(image, "SAMPLE 123", (30, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2)
    success, buffer = cv2.imencode(".png", image)
    assert success
    return bytes(buffer)


async def test_submit_then_poll_reaches_degraded_terminal_state_with_no_engines(
    app_client,  # noqa: ANN001
) -> None:
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "ocr-student@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Student",
        },
    )
    login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "ocr-student@example.com", "password": "a-very-secure-password-123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    submit_response = await app_client.post(
        "/api/v1/ocr/jobs",
        files={"file": ("doubt.png", _make_png(), "image/png")},
        data={"hint_subject": "algebra"},
        headers=headers,
    )
    assert submit_response.status_code == 202
    job = submit_response.json()["data"]
    assert job["status"] == "queued"
    job_id = job["id"]

    # `BackgroundTasks` run as part of the same ASGI response cycle
    # httpx's `ASGITransport` drives, so processing has already completed
    # by the time this poll runs.
    get_response = await app_client.get(f"/api/v1/ocr/jobs/{job_id}", headers=headers)
    assert get_response.status_code == 200
    detail = get_response.json()["data"]
    assert detail["job"]["status"] == "degraded"
    assert detail["job"]["pages_total"] == 1
    assert detail["job"]["pages_completed"] == 1
    assert detail["regions"] == []


async def test_submit_rejects_unsupported_file_type(app_client) -> None:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "ocr-badfile@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Student",
        },
    )
    login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "ocr-badfile@example.com", "password": "a-very-secure-password-123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    response = await app_client.post(
        "/api/v1/ocr/jobs",
        files={"file": ("doubt.txt", b"not an image at all", "text/plain")},
        headers=headers,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"


async def test_get_job_owned_by_another_user_returns_not_found(app_client) -> None:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "ocr-owner@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Owner",
        },
    )
    owner_login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "ocr-owner@example.com", "password": "a-very-secure-password-123"},
    )
    owner_headers = {"Authorization": f"Bearer {owner_login.json()['data']['access_token']}"}

    submit_response = await app_client.post(
        "/api/v1/ocr/jobs",
        files={"file": ("doubt.png", _make_png(), "image/png")},
        headers=owner_headers,
    )
    job_id = submit_response.json()["data"]["id"]

    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "ocr-attacker@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Attacker",
        },
    )
    attacker_login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "ocr-attacker@example.com", "password": "a-very-secure-password-123"},
    )
    attacker_headers = {"Authorization": f"Bearer {attacker_login.json()['data']['access_token']}"}

    response = await app_client.get(f"/api/v1/ocr/jobs/{job_id}", headers=attacker_headers)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "OCR_JOB_NOT_FOUND"


async def test_cancel_then_retry_lifecycle(app_client) -> None:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "ocr-lifecycle@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Student",
        },
    )
    login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "ocr-lifecycle@example.com", "password": "a-very-secure-password-123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    submit_response = await app_client.post(
        "/api/v1/ocr/jobs",
        files={"file": ("doubt.png", _make_png(), "image/png")},
        headers=headers,
    )
    job_id = submit_response.json()["data"]["id"]

    # By the time we can call DELETE, the original request's background
    # task has already run to completion (degraded, per the no-engines
    # environment) — cancellation of an already-processed job is
    # correctly rejected, which this test asserts instead of a false
    # assumption that it would still be queued.
    cancel_response = await app_client.delete(f"/api/v1/ocr/jobs/{job_id}", headers=headers)
    assert cancel_response.status_code == 409

    retry_response = await app_client.post(f"/api/v1/ocr/jobs/{job_id}/retry", headers=headers)
    assert retry_response.status_code == 200
    assert retry_response.json()["data"]["retry_count"] == 0

    # The retry response body reflects the job's state at the moment
    # `RetryOCRJobUseCase` returns — *before* the background reprocessing
    # `BackgroundTasks` schedules has actually run — so it alone can't
    # prove reprocessing succeeded. This exact gap (asserting only the
    # synchronous accept response, never polling the outcome) is why the
    # OCR retry release blocker shipped past this test undetected
    # (RELEASE_BLOCKER_REMEDIATION_REPORT.md Phase 2) — retrying an
    # already-processed job used to crash 3/3 times and land here as
    # `failed`. Poll for the real, post-reprocessing terminal state.
    poll_response = await app_client.get(f"/api/v1/ocr/jobs/{job_id}", headers=headers)
    assert poll_response.json()["data"]["job"]["status"] in ("degraded", "completed")
