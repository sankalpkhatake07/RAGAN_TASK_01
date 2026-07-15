"""Unit tests for `SubmitProcessingJobUseCase` against in-memory fakes."""

from uuid import uuid4

import pytest

from app.domain.enums import ProcessingStatus
from app.modules.chunking.application.dtos import SubmitProcessingJobRequest
from app.modules.chunking.application.use_cases.submit_use_case import SubmitProcessingJobUseCase
from app.modules.chunking.domain.exceptions import SourceNotReadyError
from app.modules.chunking.infrastructure.task_names import PROCESS_CHUNKING_JOB_TASK
from tests.unit.modules.chunking.application.fakes import (
    FakeChunkingUnitOfWork,
    FakeGetOCRJobUseCase,
    FakeQueuePort,
)


async def test_submit_creates_a_queued_job_and_enqueues_processing() -> None:
    uow = FakeChunkingUnitOfWork()
    queue = FakeQueuePort()
    use_case = SubmitProcessingJobUseCase(uow, FakeGetOCRJobUseCase(status="completed"), queue)

    result = await use_case.execute(
        SubmitProcessingJobRequest(actor_id=uuid4(), tenant_id=None, ocr_job_id=uuid4())
    )

    assert result.status == ProcessingStatus.QUEUED.value
    assert uow.committed is True
    assert queue.enqueued == [(PROCESS_CHUNKING_JOB_TASK, {"processing_job_id": str(result.id)})]
    assert uow.audit_logs.entries[0].action == "chunking.job_submitted"


async def test_submit_accepts_degraded_source_jobs() -> None:
    uow = FakeChunkingUnitOfWork()
    use_case = SubmitProcessingJobUseCase(
        uow, FakeGetOCRJobUseCase(status="degraded"), FakeQueuePort()
    )

    result = await use_case.execute(
        SubmitProcessingJobRequest(actor_id=uuid4(), tenant_id=None, ocr_job_id=uuid4())
    )

    assert result.status == ProcessingStatus.QUEUED.value


@pytest.mark.parametrize("status", ["queued", "processing", "failed"])
async def test_submit_rejects_a_not_yet_ready_source_job(status: str) -> None:
    uow = FakeChunkingUnitOfWork()
    queue = FakeQueuePort()
    use_case = SubmitProcessingJobUseCase(uow, FakeGetOCRJobUseCase(status=status), queue)

    with pytest.raises(SourceNotReadyError):
        await use_case.execute(
            SubmitProcessingJobRequest(actor_id=uuid4(), tenant_id=None, ocr_job_id=uuid4())
        )

    assert queue.enqueued == []
    assert uow.jobs.by_id == {}
