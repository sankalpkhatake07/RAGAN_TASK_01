"""Unit tests for OCR domain entities' pure state-transition logic."""

from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.enums import ProcessingStatus
from app.modules.ocr.domain.entities import OCRJob
from app.modules.ocr.domain.enums import SourceFileType


def _job(**overrides: object) -> OCRJob:
    defaults: dict[str, object] = dict(
        user_id=uuid4(),
        source_file_type=SourceFileType.PNG,
        source_storage_key="ocr-uploads/shared/u/hash.png",
        source_mime_type="image/png",
        source_file_size_bytes=1024,
        source_sha256_hash="a" * 64,
    )
    defaults.update(overrides)
    return OCRJob(**defaults)  # type: ignore[arg-type]


def test_new_job_starts_queued() -> None:
    job = _job()
    assert job.status == ProcessingStatus.QUEUED
    assert job.is_cancelled is False
    assert job.is_terminal is False


def test_start_processing_transitions_to_processing() -> None:
    job = _job()
    job.start_processing(pages_total=3)
    assert job.status == ProcessingStatus.PROCESSING
    assert job.pages_total == 3
    assert job.pages_completed == 0


def test_start_processing_rejects_non_queued_job() -> None:
    job = _job()
    job.start_processing(pages_total=1)
    with pytest.raises(ValueError, match="Cannot start processing"):
        job.start_processing(pages_total=1)


def test_record_page_completed_increments_counter() -> None:
    job = _job()
    job.start_processing(pages_total=2)
    job.record_page_completed()
    assert job.pages_completed == 1


def test_complete_sets_completed_status_when_not_degraded() -> None:
    job = _job()
    job.start_processing(pages_total=1)
    job.complete(
        overall_confidence=Decimal("0.95"),
        language_detected="en",
        engine_used=["tesseract"],
        warnings=[],
        degraded=False,
    )
    assert job.status == ProcessingStatus.COMPLETED
    assert job.overall_confidence == Decimal("0.95")
    assert job.completed_at is not None


def test_complete_sets_degraded_status_when_degraded() -> None:
    job = _job()
    job.start_processing(pages_total=1)
    job.complete(
        overall_confidence=Decimal("0.4"),
        language_detected=None,
        engine_used=["tesseract"],
        warnings=["low_confidence_page:1"],
        degraded=True,
    )
    assert job.status == ProcessingStatus.DEGRADED
    assert job.is_terminal is True


def test_record_failure_reverts_to_queued_before_retries_exhausted() -> None:
    job = _job(max_retries=3)
    exhausted = job.record_failure("boom")
    assert exhausted is False
    assert job.status == ProcessingStatus.QUEUED
    assert job.retry_count == 1
    assert job.error_message == "boom"


def test_record_failure_marks_failed_when_retries_exhausted() -> None:
    job = _job(max_retries=1)
    exhausted = job.record_failure("boom")
    assert exhausted is True
    assert job.status == ProcessingStatus.FAILED
    assert job.is_terminal is True
    assert job.completed_at is not None


def test_cancel_only_allowed_while_queued() -> None:
    job = _job()
    job.cancel()
    assert job.is_cancelled is True


def test_cancel_rejects_already_processing_job() -> None:
    job = _job()
    job.start_processing(pages_total=1)
    with pytest.raises(ValueError, match="Only a queued"):
        job.cancel()


def test_retry_resets_failed_job_to_queued() -> None:
    job = _job(max_retries=1)
    job.record_failure("boom")
    assert job.status == ProcessingStatus.FAILED

    job.retry()
    assert job.status == ProcessingStatus.QUEUED
    assert job.retry_count == 0
    assert job.error_message is None


def test_retry_rejects_non_terminal_job() -> None:
    job = _job()
    with pytest.raises(ValueError, match="Cannot retry"):
        job.retry()
