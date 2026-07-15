"""Regression tests for the OCR retry release blocker
(`docs/RELEASE_VALIDATION_REPORT.md` Phase 2): retrying an already-
processed job used to crash every time with a real PostgreSQL
`UniqueViolationError` on `uq_ocr_pages_job_id_page_number`, because
reprocessing unconditionally re-inserted pages/regions/results without
clearing the prior attempt's rows first, and concurrent retries had no
locking to serialize them.

Real PostgreSQL throughout (`_migrated_database`) — the bug is a real
database-constraint interaction that in-memory fakes cannot reproduce
(a plain dict silently overwrites by key; it never raises a unique-
constraint violation), which is exactly why the original bug shipped
past the existing (fakes-only) unit test suite undetected.
"""

import asyncio
from uuid import UUID, uuid4

import cv2
import numpy as np
from sqlalchemy import select

from app.core.config import get_settings
from app.domain.enums import ProcessingStatus
from app.infrastructure.db.session import create_engine, create_session_factory
from app.modules.ocr.application.dtos import RetryOCRJobRequest
from app.modules.ocr.application.use_cases.retry_use_case import RetryOCRJobUseCase
from app.modules.ocr.domain.entities import OCRJob
from app.modules.ocr.domain.enums import SourceFileType
from app.modules.ocr.domain.exceptions import OCRJobNotRetryableError
from app.modules.ocr.infrastructure.models import OCRJobModel, OCRPageModel, OCRResultModel
from app.modules.ocr.infrastructure.unit_of_work import OCRUnitOfWork


def _make_png(text: str = "SAMPLE 123") -> bytes:
    image = np.full((300, 400, 3), 255, dtype=np.uint8)
    cv2.putText(image, text, (30, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2)
    success, buffer = cv2.imencode(".png", image)
    assert success
    return bytes(buffer)


class _NoOpProcessingQueue:
    """A `RetryOCRJobUseCase` collaborator that never actually enqueues
    background reprocessing — these tests exercise the retry use case's
    own locking/state-transition behavior in isolation from the worker
    pipeline, which is covered separately below via the real HTTP path."""

    def __init__(self) -> None:
        self.enqueued: list[object] = []

    async def enqueue(self, ocr_job_id: object) -> None:
        self.enqueued.append(ocr_job_id)


async def _register_and_login(app_client, email: str) -> dict[str, str]:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-very-secure-password-123", "display_name": "Student"},
    )
    login = await app_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "a-very-secure-password-123"}
    )
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


# --- 1 & 8: retry a completed/degraded job reprocesses cleanly, and the
# result set is replaced, not duplicated ------------------------------------


async def test_retry_completed_job_reprocesses_without_constraint_violation(
    app_client,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    headers = await _register_and_login(app_client, "ocr-retry-completed@example.com")

    submit = await app_client.post(
        "/api/v1/ocr/jobs", files={"file": ("doubt.png", _make_png(), "image/png")}, headers=headers
    )
    assert submit.status_code == 202
    job_id = submit.json()["data"]["id"]

    first = await app_client.get(f"/api/v1/ocr/jobs/{job_id}", headers=headers)
    assert first.json()["data"]["job"]["status"] in ("degraded", "completed")

    # This exact call sequence — retry an already-processed job — is the
    # one that previously crashed 3/3 times with a real
    # `UniqueViolationError` and permanently marked the job `failed`.
    retry = await app_client.post(f"/api/v1/ocr/jobs/{job_id}/retry", headers=headers)
    assert retry.status_code == 200

    after = await app_client.get(f"/api/v1/ocr/jobs/{job_id}", headers=headers)
    after_job = after.json()["data"]["job"]
    # The regression: this used to be "failed" with retry_count == 3.
    assert after_job["status"] in ("degraded", "completed")
    assert after_job["retry_count"] == 0

    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        pages = (
            (await session.execute(select(OCRPageModel).where(OCRPageModel.ocr_job_id == job_id)))
            .scalars()
            .all()
        )
        results = (
            (
                await session.execute(
                    select(OCRResultModel).where(OCRResultModel.ocr_job_id == job_id)
                )
            )
            .scalars()
            .all()
        )
    await engine.dispose()

    # Exactly one page row (this source image is one page) and exactly one
    # result row survive the retry — the prior attempt's rows were
    # replaced, not accumulated alongside the new ones.
    assert len(pages) == 1
    assert len(results) == 1


# --- 2: retry a genuinely FAILED job succeeds ------------------------------


async def test_retry_failed_job_succeeds(
    app_client,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    headers = await _register_and_login(app_client, "ocr-retry-failed@example.com")
    me = await app_client.get("/api/v1/auth/me", headers=headers)
    user_id = UUID(me.json()["data"]["id"])

    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    # Construct a terminally FAILED job directly — real production jobs
    # reach `failed` only after 3 real processing failures, which isn't
    # the behavior under test here (that path is `test_ocr_api.py`'s own
    # concern); what matters for this regression is that *retrying* a
    # `failed` job reprocesses cleanly, whatever got it there.
    job = OCRJob(
        user_id=user_id,
        status=ProcessingStatus.FAILED,
        source_file_type=SourceFileType.PNG,
        source_storage_key=f"ocr-uploads/shared/{user_id}/regression-failed.png",
        source_mime_type="image/png",
        source_file_size_bytes=100,
        source_sha256_hash=f"failed-{uuid4()}",
        retry_count=3,
        error_message="simulated pre-existing failure",
    )
    async with OCRUnitOfWork(session_factory) as uow:
        await uow.jobs.add(job)
        await uow.commit()

    # The retry pipeline downloads from object storage by key — upload the
    # real bytes to the same key the job claims, via the real HTTP upload
    # path's storage adapter is simplest to reuse, but this file's job
    # was never uploaded through it, so seed the object store directly.
    from app.infrastructure.storage.local_filesystem_adapter import LocalFileSystemStorageAdapter

    storage = LocalFileSystemStorageAdapter(
        root_dir=settings.object_storage_local_root,
        base_url=settings.object_storage_local_base_url,
        signing_secret=settings.object_storage_local_url_signing_secret,
    )
    await storage.upload(job.source_storage_key, _make_png(), content_type="image/png")
    await engine.dispose()

    retry = await app_client.post(f"/api/v1/ocr/jobs/{job.id}/retry", headers=headers)
    assert retry.status_code == 200

    poll = await app_client.get(f"/api/v1/ocr/jobs/{job.id}", headers=headers)
    assert poll.json()["data"]["job"]["status"] in ("degraded", "completed")


# --- 3: repeated retry is deterministic and idempotent ---------------------


async def test_repeated_retry_does_not_accumulate_duplicate_rows(
    app_client,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    headers = await _register_and_login(app_client, "ocr-retry-repeated@example.com")
    submit = await app_client.post(
        "/api/v1/ocr/jobs", files={"file": ("doubt.png", _make_png(), "image/png")}, headers=headers
    )
    job_id = submit.json()["data"]["id"]

    for _ in range(3):
        retry = await app_client.post(f"/api/v1/ocr/jobs/{job_id}/retry", headers=headers)
        assert retry.status_code == 200
        poll = await app_client.get(f"/api/v1/ocr/jobs/{job_id}", headers=headers)
        assert poll.json()["data"]["job"]["status"] in ("degraded", "completed")

    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        pages = (
            (await session.execute(select(OCRPageModel).where(OCRPageModel.ocr_job_id == job_id)))
            .scalars()
            .all()
        )
        results = (
            (
                await session.execute(
                    select(OCRResultModel).where(OCRResultModel.ocr_job_id == job_id)
                )
            )
            .scalars()
            .all()
        )
    await engine.dispose()

    assert len(pages) == 1
    assert len(results) == 1


# --- 4: concurrent retry requests serialize deterministically -------------


async def test_concurrent_retry_requests_serialize_deterministically(
    app_client,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    headers = await _register_and_login(app_client, "ocr-retry-concurrent@example.com")
    me = await app_client.get("/api/v1/auth/me", headers=headers)
    user_id = UUID(me.json()["data"]["id"])

    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    job = OCRJob(
        user_id=user_id,
        status=ProcessingStatus.DEGRADED,
        source_file_type=SourceFileType.PNG,
        source_storage_key=f"ocr-uploads/shared/{user_id}/regression-concurrent.png",
        source_mime_type="image/png",
        source_file_size_bytes=100,
        source_sha256_hash=f"concurrent-{uuid4()}",
        overall_confidence=None,
    )
    async with OCRUnitOfWork(session_factory) as uow:
        await uow.jobs.add(job)
        await uow.commit()

    # Two independent UnitOfWork instances (two independent DB
    # connections/sessions from the same pool) simulate two concurrent
    # HTTP retry requests racing on the same job row.
    uow_a = OCRUnitOfWork(session_factory)
    uow_b = OCRUnitOfWork(session_factory)
    queue_a, queue_b = _NoOpProcessingQueue(), _NoOpProcessingQueue()
    use_case_a = RetryOCRJobUseCase(uow_a, queue_a)  # type: ignore[arg-type]
    use_case_b = RetryOCRJobUseCase(uow_b, queue_b)  # type: ignore[arg-type]

    request = RetryOCRJobRequest(job_id=job.id, actor_id=user_id, tenant_id=None)
    results = await asyncio.gather(
        use_case_a.execute(request), use_case_b.execute(request), return_exceptions=True
    )
    await engine.dispose()

    successes = [r for r in results if not isinstance(r, BaseException)]
    failures = [r for r in results if isinstance(r, BaseException)]

    # Deterministic, not racy: exactly one request wins (transitions the
    # job to `queued`/enqueues it), exactly one loses with the documented
    # domain error — never both succeeding (double-enqueue), never an
    # unhandled database exception escaping to the caller.
    assert len(successes) == 1
    assert len(failures) == 1
    assert isinstance(failures[0], OCRJobNotRetryableError)


# --- 5 & 6: SHA256-shared source — dedup, and retry doesn't corrupt the
# sibling job -----------------------------------------------------------


async def test_two_submissions_of_identical_content_share_one_ocr_job(
    app_client,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    headers = await _register_and_login(app_client, "ocr-dedup@example.com")
    content = _make_png("SHARED CONTENT")

    first = await app_client.post(
        "/api/v1/ocr/jobs", files={"file": ("a.png", content, "image/png")}, headers=headers
    )
    assert first.status_code == 202
    first_job_id = first.json()["data"]["id"]

    second = await app_client.post(
        "/api/v1/ocr/jobs", files={"file": ("b.png", content, "image/png")}, headers=headers
    )
    assert second.status_code == 202
    second_job_id = second.json()["data"]["id"]

    # Byte-identical content from the same submitter short-circuits to the
    # same OCR job (`OCR_DESIGN.md` §10) rather than reprocessing.
    assert first_job_id == second_job_id


async def test_retry_of_shared_source_job_leaves_sibling_reference_healthy(
    app_client,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    headers = await _register_and_login(app_client, "ocr-dedup-retry@example.com")
    content = _make_png("SHARED RETRY CONTENT")

    first = await app_client.post(
        "/api/v1/ocr/jobs", files={"file": ("a.png", content, "image/png")}, headers=headers
    )
    second = await app_client.post(
        "/api/v1/ocr/jobs", files={"file": ("b.png", content, "image/png")}, headers=headers
    )
    shared_job_id = first.json()["data"]["id"]
    assert second.json()["data"]["id"] == shared_job_id

    retry = await app_client.post(f"/api/v1/ocr/jobs/{shared_job_id}/retry", headers=headers)
    assert retry.status_code == 200

    # Both original references to the shared job resolve to the same,
    # healthy (not permanently `failed`) post-retry state — the fix
    # closes exactly the failure mode where a retry crash on a shared job
    # silently took down every document/question referencing it.
    poll_a = await app_client.get(f"/api/v1/ocr/jobs/{shared_job_id}", headers=headers)
    assert poll_a.json()["data"]["job"]["status"] in ("degraded", "completed")


# --- 7: a retry that crashes before reprocessing starts rolls back
# without destroying the previous attempt's results -------------------------


async def test_retry_download_failure_rolls_back_without_destroying_prior_results(
    app_client,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    """`Existing successful OCR results must not be destroyed before
    replacement processing succeeds` — verified here for the specific
    case where reprocessing never gets far enough to produce a
    replacement at all: the source object disappears from storage
    between the first successful run and the retry. The fix clears prior
    pages/results in the *same* transaction as `start_processing()`
    (`process_job_use_case.py`), so a crash before that transaction
    commits (the download happens after the clear, before the commit)
    rolls the delete back too — the prior attempt's rows survive intact.

    Also covers the RC-1 Phase 3 fix: a download failure that persists
    across every bounded retry attempt must reach the terminal `failed`
    state rather than leaving the job stuck `queued` forever.
    """

    headers = await _register_and_login(app_client, "ocr-retry-rollback@example.com")

    submit = await app_client.post(
        "/api/v1/ocr/jobs", files={"file": ("doubt.png", _make_png(), "image/png")}, headers=headers
    )
    job_id = submit.json()["data"]["id"]
    first_poll = await app_client.get(f"/api/v1/ocr/jobs/{job_id}", headers=headers)
    assert first_poll.json()["data"]["job"]["status"] in ("degraded", "completed")

    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        before_pages = (
            (await session.execute(select(OCRPageModel).where(OCRPageModel.ocr_job_id == job_id)))
            .scalars()
            .all()
        )
        before_results = (
            (
                await session.execute(
                    select(OCRResultModel).where(OCRResultModel.ocr_job_id == job_id)
                )
            )
            .scalars()
            .all()
        )
    assert len(before_pages) == 1
    assert len(before_results) == 1
    before_page_id = before_pages[0].id

    # Delete the real source object from storage — the retry's download
    # step will now fail for real, before any new page/result row is
    # ever inserted.
    from app.infrastructure.storage.local_filesystem_adapter import LocalFileSystemStorageAdapter

    async with session_factory() as session:
        job_row = await session.get(OCRJobModel, job_id)
        assert job_row is not None
        source_storage_key = job_row.source_storage_key
    storage = LocalFileSystemStorageAdapter(
        root_dir=settings.object_storage_local_root,
        base_url=settings.object_storage_local_base_url,
        signing_secret=settings.object_storage_local_url_signing_secret,
    )
    await storage.delete(source_storage_key)
    await engine.dispose()

    retry = await app_client.post(f"/api/v1/ocr/jobs/{job_id}/retry", headers=headers)
    assert retry.status_code == 200

    engine2 = create_engine(settings)
    session_factory2 = create_session_factory(engine2)
    async with session_factory2() as session:
        after_pages = (
            (await session.execute(select(OCRPageModel).where(OCRPageModel.ocr_job_id == job_id)))
            .scalars()
            .all()
        )
        after_results = (
            (
                await session.execute(
                    select(OCRResultModel).where(OCRResultModel.ocr_job_id == job_id)
                )
            )
            .scalars()
            .all()
        )
    await engine2.dispose()

    # The prior attempt's page/result rows survived the failed retry
    # untouched — the same row, not a re-created one — proving the clear
    # was rolled back along with everything else in that transaction,
    # not committed ahead of the (failed) replacement.
    assert len(after_pages) == 1
    assert after_pages[0].id == before_page_id
    assert len(after_results) == 1

    # RC-1 Phase 3 fix (`process_job_use_case.py`): the download call now
    # lives inside the same try/except that feeds the bounded-retry/
    # `_fail_job` path, so a download failure that persists across every
    # bounded retry attempt reaches the terminal `failed` state instead
    # of leaving the job stuck `queued` forever (see
    # RELEASE_BLOCKER_REMEDIATION_REPORT's "Remaining Risk" section,
    # cross-referenced in RC1_VALIDATION_REPORT).
    poll = await app_client.get(f"/api/v1/ocr/jobs/{job_id}", headers=headers)
    poll_job = poll.json()["data"]["job"]
    assert poll_job["status"] == "failed"
    assert poll_job["retry_count"] == 3
