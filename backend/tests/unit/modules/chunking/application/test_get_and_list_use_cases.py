"""Unit tests for `GetProcessingJobUseCase` and `ListProcessingJobsUseCase`."""

from uuid import uuid4

import pytest

from app.modules.chunking.application.dtos import GetProcessingJobRequest, ListProcessingJobsRequest
from app.modules.chunking.application.use_cases.get_use_case import GetProcessingJobUseCase
from app.modules.chunking.application.use_cases.list_use_case import ListProcessingJobsUseCase
from app.modules.chunking.domain.entities import Chunk, ChunkMetadata, ProcessingJob
from app.modules.chunking.domain.exceptions import ProcessingJobNotFoundError
from tests.unit.modules.chunking.application.fakes import FakeChunkingUnitOfWork


async def test_get_returns_job_with_its_chunks_and_metadata() -> None:
    uow = FakeChunkingUnitOfWork()
    owner = uuid4()
    job = ProcessingJob(ocr_job_id=uuid4(), created_by=owner)
    await uow.jobs.add(job)
    chunk = Chunk(
        processing_job_id=job.id,
        sequence_number=0,
        document_sequence=0,
        content="Hello world",
        content_hash="abc",
        estimated_tokens=3,
        estimated_words=2,
        estimated_characters=11,
    )
    await uow.chunks.add(chunk)
    await uow.chunk_metadata.add(ChunkMetadata(chunk_id=chunk.id))

    use_case = GetProcessingJobUseCase(uow)
    result = await use_case.execute(
        GetProcessingJobRequest(job_id=job.id, actor_id=owner, tenant_id=None, can_view_any=False)
    )

    assert result.job.id == job.id
    assert len(result.chunks) == 1
    assert result.chunks[0].content == "Hello world"
    assert result.chunks[0].metadata is not None


async def test_get_raises_not_found_for_a_different_owner_without_view_any() -> None:
    uow = FakeChunkingUnitOfWork()
    job = ProcessingJob(ocr_job_id=uuid4(), created_by=uuid4())
    await uow.jobs.add(job)

    use_case = GetProcessingJobUseCase(uow)
    with pytest.raises(ProcessingJobNotFoundError):
        await use_case.execute(
            GetProcessingJobRequest(
                job_id=job.id, actor_id=uuid4(), tenant_id=None, can_view_any=False
            )
        )


async def test_get_allows_a_different_owner_with_view_any() -> None:
    uow = FakeChunkingUnitOfWork()
    job = ProcessingJob(ocr_job_id=uuid4(), created_by=uuid4())
    await uow.jobs.add(job)

    use_case = GetProcessingJobUseCase(uow)
    result = await use_case.execute(
        GetProcessingJobRequest(job_id=job.id, actor_id=uuid4(), tenant_id=None, can_view_any=True)
    )

    assert result.job.id == job.id


async def test_list_returns_only_the_requesting_users_jobs() -> None:
    uow = FakeChunkingUnitOfWork()
    owner = uuid4()
    mine = ProcessingJob(ocr_job_id=uuid4(), created_by=owner)
    theirs = ProcessingJob(ocr_job_id=uuid4(), created_by=uuid4())
    await uow.jobs.add(mine)
    await uow.jobs.add(theirs)

    use_case = ListProcessingJobsUseCase(uow)
    results = await use_case.execute(
        ListProcessingJobsRequest(actor_id=owner, tenant_id=None, can_view_any=False)
    )

    assert [r.id for r in results] == [mine.id]
