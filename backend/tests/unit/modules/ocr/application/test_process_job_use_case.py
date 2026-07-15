"""Regression tests for RC-1 Phase 3: a source-download failure during
`ProcessOCRJobUseCase.execute()` must eventually reach a terminal state
(`failed`) rather than leaving the job stuck `queued` forever.

Before the fix, `source_bytes = await self._object_storage.download(...)`
sat outside the try/except that feeds `_fail_job`/bounded-retry, so any
download failure (missing object, storage outage) propagated uncaught
out of `execute()`. The background processor's outer handler only
logged it — the job's in-progress transaction (which had already
cleared prior pages/results) rolled back, leaving `status == QUEUED`
with no automatic path back to a terminal state.

Fast, in-memory-fake unit coverage here complements the real-Postgres
`test_ocr_retry_regression.py::test_retry_download_failure_rolls_back_
without_destroying_prior_results`, which exercises the same fix through
the real HTTP retry path against a real database.
"""

import io
from decimal import Decimal
from uuid import uuid4

from PIL import Image

from app.domain.enums import ProcessingStatus
from app.domain.ports.object_storage_port import ObjectNotFoundError
from app.modules.ocr.application.use_cases.process_job_use_case import ProcessOCRJobUseCase
from app.modules.ocr.domain.entities import OCRJob
from app.modules.ocr.domain.enums import OCREngine, SourceFileType
from app.modules.ocr.domain.ports.engine import DetectedTextBlock, EngineRecognitionResult
from tests.unit.modules.ocr.application.fakes import FakeObjectStoragePort, FakeOCRUnitOfWork


class _FakeEngine:
    """A single always-succeeding engine — irrelevant to these tests,
    since every case here fails before recognition is ever reached, but
    required to satisfy the use case's constructor."""

    engine = OCREngine.TESSERACT

    async def recognize(self, image_bytes: bytes) -> EngineRecognitionResult:
        return EngineRecognitionResult(
            engine=OCREngine.TESSERACT,
            blocks=[
                DetectedTextBlock(
                    text="stub", confidence=Decimal("0.95"), bounding_box=(0.0, 0.0, 1.0, 1.0)
                )
            ],
            language_detected="en",
        )


def _real_png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (120, 120), color="white").save(buffer, format="PNG")
    return buffer.getvalue()


def _job(**overrides: object) -> OCRJob:
    defaults: dict[str, object] = dict(
        user_id=uuid4(),
        source_file_type=SourceFileType.PNG,
        source_storage_key="missing/key.png",
        source_mime_type="image/png",
        source_file_size_bytes=10,
        source_sha256_hash="a" * 64,
    )
    defaults.update(overrides)
    return OCRJob(**defaults)  # type: ignore[arg-type]


def _use_case(uow: FakeOCRUnitOfWork, storage: FakeObjectStoragePort) -> ProcessOCRJobUseCase:
    return ProcessOCRJobUseCase(
        uow,  # type: ignore[arg-type]
        storage,  # type: ignore[arg-type]
        [_FakeEngine()],  # type: ignore[list-item]
        min_resolution_px=100,
        low_confidence_threshold=Decimal("0.5"),
        engine_timeout_seconds=5,
        max_parallel_pages=4,
    )


# --- source download failure never leaves the job stuck QUEUED ------------


async def test_source_download_failure_reaches_failed_after_bounded_retries() -> None:
    uow = FakeOCRUnitOfWork()
    storage = FakeObjectStoragePort()  # the source key is never uploaded
    job = _job()
    await uow.jobs.add(job)

    await _use_case(uow, storage).execute(job.id)

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.status == ProcessingStatus.FAILED
    assert updated.retry_count == updated.max_retries
    assert updated.error_message is not None


# --- storage unavailable (any transport-level exception, not just a
# documented "not found") is handled identically -----------------------


async def test_storage_unavailable_reaches_failed_after_bounded_retries() -> None:
    uow = FakeOCRUnitOfWork()
    storage = FakeObjectStoragePort()

    class _UnavailableStorage(FakeObjectStoragePort):
        async def download(self, key: str) -> bytes:
            raise ConnectionError("object storage backend unreachable")

    storage = _UnavailableStorage()
    job = _job()
    await uow.jobs.add(job)

    await _use_case(uow, storage).execute(job.id)

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.status == ProcessingStatus.FAILED
    assert updated.retry_count == updated.max_retries


# --- a processing exception downstream of a successful download (e.g. an
# unreadable/corrupt source) is still handled by the same path -------------


async def test_corrupt_source_processing_exception_reaches_failed() -> None:
    uow = FakeOCRUnitOfWork()
    storage = FakeObjectStoragePort()
    job = _job(source_file_type=SourceFileType.PDF, source_storage_key="corrupt.pdf")
    storage.objects[job.source_storage_key] = b"not a real pdf"
    await uow.jobs.add(job)

    await _use_case(uow, storage).execute(job.id)

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.status == ProcessingStatus.FAILED
    assert updated.retry_count == updated.max_retries


# --- retry exhaustion: exactly `max_retries` attempts, never more ---------


async def test_retry_exhaustion_stops_at_configured_max_retries() -> None:
    uow = FakeOCRUnitOfWork()
    storage = FakeObjectStoragePort()
    job = _job()
    job.max_retries = 2
    await uow.jobs.add(job)

    await _use_case(uow, storage).execute(job.id)

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.status == ProcessingStatus.FAILED
    assert updated.retry_count == 2


# --- successful retry after a transient failure recovers cleanly ----------


async def test_transient_download_failure_then_recovery_completes_job() -> None:
    uow = FakeOCRUnitOfWork()

    class _FlakyStorage(FakeObjectStoragePort):
        def __init__(self) -> None:
            super().__init__()
            self.attempts = 0

        async def download(self, key: str) -> bytes:
            self.attempts += 1
            if self.attempts == 1:
                raise ObjectNotFoundError(key)
            return await super().download(key)

    storage = _FlakyStorage()
    job = _job()
    storage.objects[job.source_storage_key] = _real_png_bytes()
    await uow.jobs.add(job)

    await _use_case(uow, storage).execute(job.id)

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    # First attempt fails (bounded retry, not yet exhausted at
    # max_retries=3), immediately re-enters `execute()`, and the second
    # attempt's download succeeds — recognition then runs against the
    # fake engine and the job reaches a real terminal success state.
    assert updated.status in (ProcessingStatus.COMPLETED, ProcessingStatus.DEGRADED)
    assert updated.retry_count == 1
    assert storage.attempts == 2


# --- state transition validity: a download failure never skips QUEUED
# and jumps straight to a non-terminal, non-QUEUED limbo state -------------


async def test_download_failure_never_leaves_job_in_non_terminal_non_queued_state() -> None:
    uow = FakeOCRUnitOfWork()
    storage = FakeObjectStoragePort()
    job = _job()
    job.max_retries = 1
    await uow.jobs.add(job)

    await _use_case(uow, storage).execute(job.id)

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    # With max_retries=1, the single attempt exhausts immediately —
    # the job must land on the terminal FAILED state, never PROCESSING
    # (which would imply pages were being worked on) and never remain
    # QUEUED (the exact regression this fix closes).
    assert updated.status == ProcessingStatus.FAILED
    assert updated.is_terminal is True


# --- audit/event behavior: the failure is observable via the job's own
# persisted trail (error_message + retry_count), the only audit surface
# this pipeline exposes today (`_fail_job` logs a structured warning;
# no separate AuditLogEntry is written for background-pipeline retries,
# unlike the user-facing cancel/retry use cases) ----------------------------


async def test_download_failure_records_observable_error_trail() -> None:
    uow = FakeOCRUnitOfWork()
    storage = FakeObjectStoragePort()
    job = _job()
    await uow.jobs.add(job)

    await _use_case(uow, storage).execute(job.id)

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.error_message is not None
    # No spurious audit entries are fabricated for this pipeline path —
    # asserting the fake's audit log stays empty guards against a future
    # regression that silently starts (or stops) writing them without a
    # corresponding architecture decision.
    assert uow.audit_logs.entries == []
