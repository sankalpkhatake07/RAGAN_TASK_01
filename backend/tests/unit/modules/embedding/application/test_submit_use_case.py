"""Unit tests for `SubmitEmbeddingJobUseCase` against in-memory fakes."""

from uuid import uuid4

import pytest

from app.core.config import Settings
from app.domain.enums import ProcessingStatus
from app.modules.embedding.application.dtos import SubmitEmbeddingJobRequest
from app.modules.embedding.application.use_cases.submit_use_case import SubmitEmbeddingJobUseCase
from app.modules.embedding.domain.exceptions import SourceNotReadyError
from app.modules.embedding.infrastructure.task_names import PROCESS_EMBEDDING_JOB_TASK
from tests.unit.modules.embedding.application.fakes import (
    FakeEmbeddingUnitOfWork,
    FakeGetProcessingJobUseCase,
    FakeQueuePort,
)


def _settings() -> Settings:
    return Settings(
        database_url="postgresql+asyncpg://u:p@localhost/db",
        redis_url="redis://localhost",
        qdrant_url="http://localhost:6333",
        jwt_private_key="x",
        jwt_public_key="y",
    )


async def test_submit_creates_a_queued_job_and_bootstraps_the_default_version() -> None:
    uow = FakeEmbeddingUnitOfWork()
    queue = FakeQueuePort()
    use_case = SubmitEmbeddingJobUseCase(
        uow, FakeGetProcessingJobUseCase(status="completed"), queue, _settings()
    )

    result = await use_case.execute(
        SubmitEmbeddingJobRequest(actor_id=uuid4(), tenant_id=None, processing_job_id=uuid4())
    )

    assert result.status == ProcessingStatus.QUEUED.value
    assert uow.committed is True
    assert queue.enqueued == [(PROCESS_EMBEDDING_JOB_TASK, {"embedding_job_id": str(result.id)})]
    assert uow.audit_logs.entries[0].action == "embedding.job_submitted"

    active = await uow.versions.get_active()
    assert active is not None
    assert active.id == result.embedding_version_id


async def test_submit_accepts_degraded_source_jobs() -> None:
    uow = FakeEmbeddingUnitOfWork()
    use_case = SubmitEmbeddingJobUseCase(
        uow, FakeGetProcessingJobUseCase(status="degraded"), FakeQueuePort(), _settings()
    )

    result = await use_case.execute(
        SubmitEmbeddingJobRequest(actor_id=uuid4(), tenant_id=None, processing_job_id=uuid4())
    )

    assert result.status == ProcessingStatus.QUEUED.value


@pytest.mark.parametrize("status", ["queued", "processing", "failed"])
async def test_submit_rejects_a_not_yet_ready_source_job(status: str) -> None:
    uow = FakeEmbeddingUnitOfWork()
    queue = FakeQueuePort()
    use_case = SubmitEmbeddingJobUseCase(
        uow, FakeGetProcessingJobUseCase(status=status), queue, _settings()
    )

    with pytest.raises(SourceNotReadyError):
        await use_case.execute(
            SubmitEmbeddingJobRequest(actor_id=uuid4(), tenant_id=None, processing_job_id=uuid4())
        )

    assert queue.enqueued == []
    assert uow.jobs.by_id == {}
