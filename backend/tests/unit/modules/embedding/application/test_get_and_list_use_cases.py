"""Unit tests for `GetEmbeddingJobUseCase` and `ListEmbeddingJobsUseCase`."""

from uuid import uuid4

import pytest

from app.modules.embedding.application.dtos import GetEmbeddingJobRequest, ListEmbeddingJobsRequest
from app.modules.embedding.application.use_cases.get_use_case import GetEmbeddingJobUseCase
from app.modules.embedding.application.use_cases.list_use_case import ListEmbeddingJobsUseCase
from app.modules.embedding.domain.entities import EmbeddingJob
from app.modules.embedding.domain.exceptions import EmbeddingJobNotFoundError
from tests.unit.modules.embedding.application.fakes import FakeEmbeddingUnitOfWork


async def test_get_returns_the_owners_job() -> None:
    uow = FakeEmbeddingUnitOfWork()
    owner = uuid4()
    job = EmbeddingJob(processing_job_id=uuid4(), embedding_version_id=uuid4(), created_by=owner)
    await uow.jobs.add(job)

    use_case = GetEmbeddingJobUseCase(uow)
    result = await use_case.execute(
        GetEmbeddingJobRequest(job_id=job.id, actor_id=owner, tenant_id=None, can_view_any=False)
    )

    assert result.id == job.id


async def test_get_raises_not_found_for_a_different_owner_without_view_any() -> None:
    uow = FakeEmbeddingUnitOfWork()
    job = EmbeddingJob(processing_job_id=uuid4(), embedding_version_id=uuid4(), created_by=uuid4())
    await uow.jobs.add(job)

    use_case = GetEmbeddingJobUseCase(uow)
    with pytest.raises(EmbeddingJobNotFoundError):
        await use_case.execute(
            GetEmbeddingJobRequest(
                job_id=job.id, actor_id=uuid4(), tenant_id=None, can_view_any=False
            )
        )


async def test_get_allows_a_different_owner_with_view_any() -> None:
    uow = FakeEmbeddingUnitOfWork()
    job = EmbeddingJob(processing_job_id=uuid4(), embedding_version_id=uuid4(), created_by=uuid4())
    await uow.jobs.add(job)

    use_case = GetEmbeddingJobUseCase(uow)
    result = await use_case.execute(
        GetEmbeddingJobRequest(job_id=job.id, actor_id=uuid4(), tenant_id=None, can_view_any=True)
    )

    assert result.id == job.id


async def test_list_returns_only_the_requesting_users_jobs() -> None:
    uow = FakeEmbeddingUnitOfWork()
    owner = uuid4()
    mine = EmbeddingJob(processing_job_id=uuid4(), embedding_version_id=uuid4(), created_by=owner)
    theirs = EmbeddingJob(
        processing_job_id=uuid4(), embedding_version_id=uuid4(), created_by=uuid4()
    )
    await uow.jobs.add(mine)
    await uow.jobs.add(theirs)

    use_case = ListEmbeddingJobsUseCase(uow)
    results = await use_case.execute(
        ListEmbeddingJobsRequest(actor_id=owner, tenant_id=None, can_view_any=False)
    )

    assert [r.id for r in results] == [mine.id]
