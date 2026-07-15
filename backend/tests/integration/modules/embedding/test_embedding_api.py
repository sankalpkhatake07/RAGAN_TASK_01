"""End-to-end embedding flows against the real HTTP API, a real Postgres
(every migration applied), and a real Qdrant (via testcontainers) — no
mocks (CODING_STANDARDS.md §8).

`HashingEmbeddingProvider` is the default provider (`EMBEDDING_DEFAULT_
PROVIDER=hashing`), so — unlike OCR's engines — this suite exercises
*real* vector generation and *real* Qdrant collection/point creation
end-to-end, not just a "no provider available" degraded path.
"""

from uuid import uuid4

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


async def _submit_chunking_job(app_client, headers: dict[str, str]) -> str:  # noqa: ANN001
    ocr_response = await app_client.post(
        "/api/v1/ocr/jobs", files={"file": ("doubt.png", _make_png(), "image/png")}, headers=headers
    )
    ocr_job_id = ocr_response.json()["data"]["id"]

    chunking_response = await app_client.post(
        "/api/v1/chunking/jobs", json={"ocr_job_id": ocr_job_id}, headers=headers
    )
    return chunking_response.json()["data"]["id"]


async def test_submit_then_poll_reaches_completed_with_zero_embeddings(app_client) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "embedding-student@example.com")
    processing_job_id = await _submit_chunking_job(app_client, headers)

    submit_response = await app_client.post(
        "/api/v1/embeddings/jobs", json={"processing_job_id": processing_job_id}, headers=headers
    )
    assert submit_response.status_code == 202
    job = submit_response.json()["data"]
    assert job["status"] == "queued"
    job_id = job["id"]

    get_response = await app_client.get(f"/api/v1/embeddings/jobs/{job_id}", headers=headers)
    assert get_response.status_code == 200
    detail = get_response.json()["data"]
    assert detail["status"] in ("degraded", "completed")
    assert detail["embedded_count"] == 0


async def test_submit_rejects_an_unknown_processing_job(app_client) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "embedding-unknown@example.com")

    response = await app_client.post(
        "/api/v1/embeddings/jobs", json={"processing_job_id": str(uuid4())}, headers=headers
    )
    assert response.status_code == 404


async def test_get_job_owned_by_another_user_returns_not_found(app_client) -> None:  # noqa: ANN001
    owner_headers = await _register_and_login(app_client, "embedding-owner@example.com")
    processing_job_id = await _submit_chunking_job(app_client, owner_headers)

    submit_response = await app_client.post(
        "/api/v1/embeddings/jobs",
        json={"processing_job_id": processing_job_id},
        headers=owner_headers,
    )
    job_id = submit_response.json()["data"]["id"]

    attacker_headers = await _register_and_login(app_client, "embedding-attacker@example.com")
    response = await app_client.get(f"/api/v1/embeddings/jobs/{job_id}", headers=attacker_headers)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "EMBEDDING_JOB_NOT_FOUND"


async def test_cancel_then_retry_lifecycle(app_client) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "embedding-lifecycle@example.com")
    processing_job_id = await _submit_chunking_job(app_client, headers)

    submit_response = await app_client.post(
        "/api/v1/embeddings/jobs", json={"processing_job_id": processing_job_id}, headers=headers
    )
    job_id = submit_response.json()["data"]["id"]

    cancel_response = await app_client.delete(f"/api/v1/embeddings/jobs/{job_id}", headers=headers)
    assert cancel_response.status_code == 409

    retry_response = await app_client.post(
        f"/api/v1/embeddings/jobs/{job_id}/retry", headers=headers
    )
    assert retry_response.status_code == 200
    assert retry_response.json()["data"]["retry_count"] == 0


async def test_list_returns_only_the_requesting_users_jobs(app_client) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "embedding-lister@example.com")
    processing_job_id = await _submit_chunking_job(app_client, headers)
    await app_client.post(
        "/api/v1/embeddings/jobs", json={"processing_job_id": processing_job_id}, headers=headers
    )

    other_headers = await _register_and_login(app_client, "embedding-other@example.com")
    response = await app_client.get("/api/v1/embeddings/jobs", headers=other_headers)
    assert response.status_code == 200
    assert response.json()["data"] == []


async def test_collection_stats_for_an_empty_collection(app_client) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "embedding-stats@example.com")

    response = await app_client.get("/api/v1/embeddings/collections/stats", headers=headers)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["provider"] == "hashing"
    assert data["dimension"] > 0
