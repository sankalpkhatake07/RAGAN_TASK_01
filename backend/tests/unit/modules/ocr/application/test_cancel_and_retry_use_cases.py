"""Unit tests for `CancelOCRJobUseCase` and `RetryOCRJobUseCase`."""

from uuid import uuid4

import pytest

from app.modules.ocr.application.dtos import CancelOCRJobRequest, RetryOCRJobRequest
from app.modules.ocr.application.use_cases.cancel_use_case import CancelOCRJobUseCase
from app.modules.ocr.application.use_cases.retry_use_case import RetryOCRJobUseCase
from app.modules.ocr.domain.entities import OCRJob
from app.modules.ocr.domain.enums import SourceFileType
from app.modules.ocr.domain.exceptions import (
    OCRJobNotCancellableError,
    OCRJobNotFoundError,
    OCRJobNotRetryableError,
)
from tests.unit.modules.ocr.application.fakes import FakeOCRProcessingQueuePort, FakeOCRUnitOfWork


def _job(owner_id, **overrides: object) -> OCRJob:  # noqa: ANN001
    defaults: dict[str, object] = dict(
        user_id=owner_id,
        source_file_type=SourceFileType.PNG,
        source_storage_key="k",
        source_mime_type="image/png",
        source_file_size_bytes=10,
        source_sha256_hash="a" * 64,
    )
    defaults.update(overrides)
    return OCRJob(**defaults)  # type: ignore[arg-type]


async def test_cancel_marks_queued_job_cancelled_and_audits() -> None:
    uow = FakeOCRUnitOfWork()
    owner_id = uuid4()
    job = _job(owner_id)
    await uow.jobs.add(job)

    await CancelOCRJobUseCase(uow).execute(
        CancelOCRJobRequest(job_id=job.id, actor_id=owner_id, tenant_id=None)
    )

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.is_cancelled is True
    assert uow.audit_logs.entries[0].action == "ocr.job_cancelled"


async def test_cancel_raises_not_found_for_non_owner() -> None:
    uow = FakeOCRUnitOfWork()
    job = _job(uuid4())
    await uow.jobs.add(job)

    with pytest.raises(OCRJobNotFoundError):
        await CancelOCRJobUseCase(uow).execute(
            CancelOCRJobRequest(job_id=job.id, actor_id=uuid4(), tenant_id=None)
        )


async def test_cancel_rejects_already_processing_job() -> None:
    uow = FakeOCRUnitOfWork()
    owner_id = uuid4()
    job = _job(owner_id)
    job.start_processing(pages_total=1)
    await uow.jobs.add(job)

    with pytest.raises(OCRJobNotCancellableError):
        await CancelOCRJobUseCase(uow).execute(
            CancelOCRJobRequest(job_id=job.id, actor_id=owner_id, tenant_id=None)
        )


async def test_retry_requeues_a_failed_job_and_enqueues_processing() -> None:
    uow = FakeOCRUnitOfWork()
    queue = FakeOCRProcessingQueuePort()
    owner_id = uuid4()
    job = _job(owner_id, max_retries=1)
    job.record_failure("boom")
    await uow.jobs.add(job)

    result = await RetryOCRJobUseCase(uow, queue).execute(
        RetryOCRJobRequest(job_id=job.id, actor_id=owner_id, tenant_id=None)
    )

    assert result.retry_count == 0
    assert len(queue.enqueued) == 1
    assert uow.audit_logs.entries[0].action == "ocr.job_retried"


async def test_retry_rejects_non_terminal_job() -> None:
    uow = FakeOCRUnitOfWork()
    queue = FakeOCRProcessingQueuePort()
    owner_id = uuid4()
    job = _job(owner_id)
    await uow.jobs.add(job)

    with pytest.raises(OCRJobNotRetryableError):
        await RetryOCRJobUseCase(uow, queue).execute(
            RetryOCRJobRequest(job_id=job.id, actor_id=owner_id, tenant_id=None)
        )
