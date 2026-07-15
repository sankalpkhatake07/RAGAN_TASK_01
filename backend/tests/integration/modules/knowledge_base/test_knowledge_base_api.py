"""End-to-end Knowledge Base tests against the real HTTP API and a real
Postgres — no mocks (CODING_STANDARDS.md §8).

No OCR engine binary is available in this sandbox (the same honest
scope note every OCR-adjacent integration test in this codebase
carries), so an uploaded document's OCR job reaches `degraded` with no
usable text — `GetDocumentUseCase` correctly resolves this to `FAILED`
rather than hanging or silently fabricating a chunking job.
"""

import cv2
import numpy as np


def _make_png() -> bytes:
    image = np.full((300, 400, 3), 255, dtype=np.uint8)
    cv2.putText(image, "SAMPLE 123", (30, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2)
    success, buffer = cv2.imencode(".png", image)
    assert success
    return bytes(buffer)


async def test_upload_document_requires_permission(app_client) -> None:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "kb-student@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Student",
        },
    )
    login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "kb-student@example.com", "password": "a-very-secure-password-123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    response = await app_client.post(
        "/api/v1/admin/documents",
        files={"file": ("notes.png", _make_png(), "image/png")},
        data={"title": "Calculus Notes"},
        headers=headers,
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "INSUFFICIENT_PERMISSION"


async def test_upload_document_creates_versioned_entry_and_submits_ocr(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    response = await app_client.post(
        "/api/v1/admin/documents",
        files={"file": ("notes.png", _make_png(), "image/png")},
        data={"title": "Photosynthesis Notes", "subject": "Biology"},
        headers=platform_admin_headers,
    )
    assert response.status_code == 202
    data = response.json()["data"]
    assert data["version"] == 1
    assert data["status"] == "processing"
    assert data["source_ocr_job_id"] is not None
    document_id = data["id"]

    get_response = await app_client.get(
        f"/api/v1/admin/documents/{document_id}", headers=platform_admin_headers
    )
    assert get_response.status_code == 200
    assert get_response.json()["data"]["status"] in ("processing", "failed")


async def test_reupload_same_title_creates_new_version_and_supersedes_prior(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    first = await app_client.post(
        "/api/v1/admin/documents",
        files={"file": ("v1.png", _make_png(), "image/png")},
        data={"title": "Algebra Basics"},
        headers=platform_admin_headers,
    )
    first_id = first.json()["data"]["id"]

    second = await app_client.post(
        "/api/v1/admin/documents",
        files={"file": ("v2.png", _make_png(), "image/png")},
        data={"title": "Algebra Basics"},
        headers=platform_admin_headers,
    )
    assert second.json()["data"]["version"] == 2

    first_after = await app_client.get(
        f"/api/v1/admin/documents/{first_id}", headers=platform_admin_headers
    )
    assert first_after.json()["data"]["status"] == "superseded"
    assert first_after.json()["data"]["superseded_by_document_id"] == second.json()["data"]["id"]


async def test_list_documents_returns_uploaded_documents(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    await app_client.post(
        "/api/v1/admin/documents",
        files={"file": ("list-test.png", _make_png(), "image/png")},
        data={"title": "List Test Document"},
        headers=platform_admin_headers,
    )
    response = await app_client.get("/api/v1/admin/documents", headers=platform_admin_headers)
    assert response.status_code == 200
    titles = [d["title"] for d in response.json()["data"]]
    assert "List Test Document" in titles
