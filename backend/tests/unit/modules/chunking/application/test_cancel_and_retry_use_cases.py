"""Unit tests for `CancelProcessingJobUseCase` and `RetryProcessingJobUseCase`."""

from uuid import uuid4

import pytest

from app.domain.enums import ProcessingStatus
from app.modules.chunking.application.dtos import (
    CancelProcessingJobRequest,
    RetryProcessingJobRequest,
)
from app.modules.chunking.application.use_cases.cancel_use_case import CancelProcessingJobUseCase
from app.modules.chunking.application.use_cases.retry_use_case import RetryProcessingJobUseCase
from app.modules.chunking.domain.entities import ProcessingJob
from app.modules.chunking.domain.exceptions import (
    ProcessingJobNotCancellableError,
    ProcessingJobNotFoundError,
    ProcessingJobNotRetryableError,
)
from app.modules.chunking.infrastructure.task_names import PROCESS_CHUNKING_JOB_TASK
from tests.unit.modules.chunking.application.fakes import FakeChunkingUnitOfWork, FakeQueuePort


async def test_cancel_cancels_a_queued_job() -> None:
    uow = FakeChunkingUnitOfWork()
    owner = uuid4()
    job = ProcessingJob(ocr_job_id=uuid4(), created_by=owner)
    await uow.jobs.add(job)

    use_case = CancelProcessingJobUseCase(uow)
    await use_case.execute(
        CancelProcessingJobRequest(job_id=job.id, actor_id=owner, tenant_id=None)
    )

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.is_cancelled is True
    assert uow.audit_logs.entries[0].action == "chunking.job_cancelled"


async def test_cancel_rejects_a_job_not_owned_by_the_actor() -> None:
    uow = FakeChunkingUnitOfWork()
    job = ProcessingJob(ocr_job_id=uuid4(), created_by=uuid4())
    await uow.jobs.add(job)

    use_case = CancelProcessingJobUseCase(uow)
    with pytest.raises(ProcessingJobNotFoundError):
        await use_case.execute(
            CancelProcessingJobRequest(job_id=job.id, actor_id=uuid4(), tenant_id=None)
        )


async def test_cancel_rejects_an_already_processing_job() -> None:
    uow = FakeChunkingUnitOfWork()
    owner = uuid4()
    job = ProcessingJob(ocr_job_id=uuid4(), created_by=owner)
    job.start_processing()
    await uow.jobs.add(job)

    use_case = CancelProcessingJobUseCase(uow)
    with pytest.raises(ProcessingJobNotCancellableError):
        await use_case.execute(
            CancelProcessingJobRequest(job_id=job.id, actor_id=owner, tenant_id=None)
        )


async def test_retry_requeues_a_failed_job_and_enqueues_processing() -> None:
    uow = FakeChunkingUnitOfWork()
    queue = FakeQueuePort()
    owner = uuid4()
    job = ProcessingJob(ocr_job_id=uuid4(), created_by=owner, max_retries=1)
    job.start_processing()
    job.record_failure("boom")
    await uow.jobs.add(job)

    use_case = RetryProcessingJobUseCase(uow, queue)
    result = await use_case.execute(
        RetryProcessingJobRequest(job_id=job.id, actor_id=owner, tenant_id=None)
    )

    assert result.status == ProcessingStatus.QUEUED.value
    assert queue.enqueued == [(PROCESS_CHUNKING_JOB_TASK, {"processing_job_id": str(job.id)})]
    assert uow.audit_logs.entries[0].action == "chunking.job_retried"


async def test_retry_rejects_a_still_queued_job() -> None:
    uow = FakeChunkingUnitOfWork()
    owner = uuid4()
    job = ProcessingJob(ocr_job_id=uuid4(), created_by=owner)
    await uow.jobs.add(job)

    use_case = RetryProcessingJobUseCase(uow, FakeQueuePort())
    with pytest.raises(ProcessingJobNotRetryableError):
        await use_case.execute(
            RetryProcessingJobRequest(job_id=job.id, actor_id=owner, tenant_id=None)
        )
