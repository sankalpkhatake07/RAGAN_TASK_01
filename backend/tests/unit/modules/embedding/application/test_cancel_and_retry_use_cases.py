"""Unit tests for `CancelEmbeddingJobUseCase` and `RetryEmbeddingJobUseCase`."""

from uuid import uuid4

import pytest

from app.domain.enums import ProcessingStatus
from app.modules.embedding.application.dtos import (
    CancelEmbeddingJobRequest,
    RetryEmbeddingJobRequest,
)
from app.modules.embedding.application.use_cases.cancel_use_case import CancelEmbeddingJobUseCase
from app.modules.embedding.application.use_cases.retry_use_case import RetryEmbeddingJobUseCase
from app.modules.embedding.domain.entities import EmbeddingJob
from app.modules.embedding.domain.exceptions import (
    EmbeddingJobNotCancellableError,
    EmbeddingJobNotFoundError,
    EmbeddingJobNotRetryableError,
)
from app.modules.embedding.infrastructure.task_names import PROCESS_EMBEDDING_JOB_TASK
from tests.unit.modules.embedding.application.fakes import FakeEmbeddingUnitOfWork, FakeQueuePort


async def test_cancel_cancels_a_queued_job() -> None:
    uow = FakeEmbeddingUnitOfWork()
    owner = uuid4()
    job = EmbeddingJob(processing_job_id=uuid4(), embedding_version_id=uuid4(), created_by=owner)
    await uow.jobs.add(job)

    use_case = CancelEmbeddingJobUseCase(uow)
    await use_case.execute(CancelEmbeddingJobRequest(job_id=job.id, actor_id=owner, tenant_id=None))

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.is_cancelled is True
    assert uow.audit_logs.entries[0].action == "embedding.job_cancelled"


async def test_cancel_rejects_a_job_not_owned_by_the_actor() -> None:
    uow = FakeEmbeddingUnitOfWork()
    job = EmbeddingJob(processing_job_id=uuid4(), embedding_version_id=uuid4(), created_by=uuid4())
    await uow.jobs.add(job)

    use_case = CancelEmbeddingJobUseCase(uow)
    with pytest.raises(EmbeddingJobNotFoundError):
        await use_case.execute(
            CancelEmbeddingJobRequest(job_id=job.id, actor_id=uuid4(), tenant_id=None)
        )


async def test_cancel_rejects_an_already_processing_job() -> None:
    uow = FakeEmbeddingUnitOfWork()
    owner = uuid4()
    job = EmbeddingJob(processing_job_id=uuid4(), embedding_version_id=uuid4(), created_by=owner)
    job.start_processing(total_chunks=1)
    await uow.jobs.add(job)

    use_case = CancelEmbeddingJobUseCase(uow)
    with pytest.raises(EmbeddingJobNotCancellableError):
        await use_case.execute(
            CancelEmbeddingJobRequest(job_id=job.id, actor_id=owner, tenant_id=None)
        )


async def test_retry_requeues_a_failed_job_and_enqueues_processing() -> None:
    uow = FakeEmbeddingUnitOfWork()
    queue = FakeQueuePort()
    owner = uuid4()
    job = EmbeddingJob(
        processing_job_id=uuid4(), embedding_version_id=uuid4(), created_by=owner, max_retries=1
    )
    job.start_processing(total_chunks=1)
    job.record_failure("boom")
    await uow.jobs.add(job)

    use_case = RetryEmbeddingJobUseCase(uow, queue)
    result = await use_case.execute(
        RetryEmbeddingJobRequest(job_id=job.id, actor_id=owner, tenant_id=None)
    )

    assert result.status == ProcessingStatus.QUEUED.value
    assert queue.enqueued == [(PROCESS_EMBEDDING_JOB_TASK, {"embedding_job_id": str(job.id)})]
    assert uow.audit_logs.entries[0].action == "embedding.job_retried"


async def test_retry_rejects_a_still_queued_job() -> None:
    uow = FakeEmbeddingUnitOfWork()
    owner = uuid4()
    job = EmbeddingJob(processing_job_id=uuid4(), embedding_version_id=uuid4(), created_by=owner)
    await uow.jobs.add(job)

    use_case = RetryEmbeddingJobUseCase(uow, FakeQueuePort())
    with pytest.raises(EmbeddingJobNotRetryableError):
        await use_case.execute(
            RetryEmbeddingJobRequest(job_id=job.id, actor_id=owner, tenant_id=None)
        )
