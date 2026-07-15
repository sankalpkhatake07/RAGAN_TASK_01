"""Unit tests for `ProcessingJob`'s state machine."""

from uuid import uuid4

import pytest

from app.domain.enums import ProcessingStatus
from app.modules.chunking.domain.entities import ProcessingJob


def _job(**overrides: object) -> ProcessingJob:
    defaults: dict[str, object] = {"ocr_job_id": uuid4(), "created_by": uuid4()}
    defaults.update(overrides)
    return ProcessingJob(**defaults)  # type: ignore[arg-type]


def test_new_job_starts_queued() -> None:
    job = _job()
    assert job.status == ProcessingStatus.QUEUED
    assert job.is_cancelled is False
    assert job.is_terminal is False


def test_start_processing_transitions_to_processing() -> None:
    job = _job()
    job.start_processing()
    assert job.status == ProcessingStatus.PROCESSING


def test_start_processing_rejects_non_queued_job() -> None:
    job = _job()
    job.start_processing()
    with pytest.raises(ValueError, match="Cannot start processing"):
        job.start_processing()


def test_cancel_only_allowed_while_queued() -> None:
    job = _job()
    job.cancel()
    assert job.is_cancelled is True

    other = _job()
    other.start_processing()
    with pytest.raises(ValueError, match="Only a queued"):
        other.cancel()


def test_start_processing_rejects_cancelled_job() -> None:
    job = _job()
    job.cancel()
    with pytest.raises(ValueError, match="cancelled"):
        job.start_processing()


def test_complete_marks_completed_when_not_degraded() -> None:
    job = _job()
    job.start_processing()
    job.complete(chunks_created=5, degraded=False)
    assert job.status == ProcessingStatus.COMPLETED
    assert job.chunks_created == 5
    assert job.completed_at is not None
    assert job.is_terminal is True


def test_complete_marks_degraded() -> None:
    job = _job()
    job.start_processing()
    job.complete(chunks_created=2, degraded=True)
    assert job.status == ProcessingStatus.DEGRADED
    assert job.is_terminal is True


def test_record_failure_retries_until_exhausted() -> None:
    job = _job(max_retries=2)
    job.start_processing()

    exhausted_first = job.record_failure("boom")
    assert exhausted_first is False
    assert job.status == ProcessingStatus.QUEUED
    assert job.retry_count == 1

    job.start_processing()
    exhausted_second = job.record_failure("boom again")
    assert exhausted_second is True
    assert job.status == ProcessingStatus.FAILED
    assert job.is_terminal is True


def test_retry_resets_a_failed_job() -> None:
    job = _job(max_retries=2)
    job.start_processing()
    job.record_failure("boom")
    job.start_processing()
    job.record_failure("boom again")
    assert job.status == ProcessingStatus.FAILED

    job.retry()
    assert job.status == ProcessingStatus.QUEUED
    assert job.retry_count == 0
    assert job.error_message is None


def test_retry_rejects_non_terminal_job() -> None:
    job = _job()
    with pytest.raises(ValueError, match="Cannot retry"):
        job.retry()
