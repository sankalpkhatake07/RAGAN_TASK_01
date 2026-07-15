"""Unit tests for `EmbeddingJob`'s state machine."""

from uuid import uuid4

import pytest

from app.domain.enums import ProcessingStatus
from app.modules.embedding.domain.entities import EmbeddingJob


def _job(**overrides: object) -> EmbeddingJob:
    defaults: dict[str, object] = {
        "processing_job_id": uuid4(),
        "embedding_version_id": uuid4(),
        "created_by": uuid4(),
    }
    defaults.update(overrides)
    return EmbeddingJob(**defaults)  # type: ignore[arg-type]


def test_new_job_starts_queued() -> None:
    job = _job()
    assert job.status == ProcessingStatus.QUEUED
    assert job.is_cancelled is False
    assert job.is_terminal is False


def test_start_processing_sets_total_chunks() -> None:
    job = _job()
    job.start_processing(total_chunks=10)
    assert job.status == ProcessingStatus.PROCESSING
    assert job.total_chunks == 10


def test_start_processing_rejects_non_queued_job() -> None:
    job = _job()
    job.start_processing(total_chunks=1)
    with pytest.raises(ValueError, match="Cannot start processing"):
        job.start_processing(total_chunks=1)


def test_cancel_only_allowed_while_queued() -> None:
    job = _job()
    job.cancel()
    assert job.is_cancelled is True

    other = _job()
    other.start_processing(total_chunks=1)
    with pytest.raises(ValueError, match="Only a queued"):
        other.cancel()


def test_record_progress_does_not_change_status() -> None:
    job = _job()
    job.start_processing(total_chunks=5)
    job.record_progress(embedded_count=3, skipped_count=1)
    assert job.status == ProcessingStatus.PROCESSING
    assert job.embedded_count == 3
    assert job.skipped_count == 1


def test_complete_marks_completed_when_not_degraded() -> None:
    job = _job()
    job.start_processing(total_chunks=5)
    job.complete(embedded_count=4, skipped_count=1, degraded=False)
    assert job.status == ProcessingStatus.COMPLETED
    assert job.embedded_count == 4
    assert job.skipped_count == 1
    assert job.completed_at is not None
    assert job.is_terminal is True


def test_complete_marks_degraded() -> None:
    job = _job()
    job.start_processing(total_chunks=1)
    job.complete(embedded_count=0, skipped_count=0, degraded=True)
    assert job.status == ProcessingStatus.DEGRADED
    assert job.is_terminal is True


def test_record_failure_retries_until_exhausted() -> None:
    job = _job(max_retries=2)
    job.start_processing(total_chunks=1)

    exhausted_first = job.record_failure("boom")
    assert exhausted_first is False
    assert job.status == ProcessingStatus.QUEUED
    assert job.retry_count == 1

    job.start_processing(total_chunks=1)
    exhausted_second = job.record_failure("boom again")
    assert exhausted_second is True
    assert job.status == ProcessingStatus.FAILED
    assert job.is_terminal is True


def test_retry_resets_a_failed_job() -> None:
    job = _job(max_retries=2)
    job.start_processing(total_chunks=1)
    job.record_failure("boom")
    job.start_processing(total_chunks=1)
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
