"""Unit tests for `ProcessChunkingJobUseCase` against in-memory fakes."""

from types import SimpleNamespace
from uuid import uuid4

from app.domain.enums import ProcessingStatus
from app.modules.chunking.application.use_cases.process_job_use_case import (
    ProcessChunkingJobUseCase,
)
from app.modules.chunking.domain.entities import ProcessingJob
from app.modules.chunking.domain.enums import ChunkType
from tests.unit.modules.chunking.application.fakes import (
    FakeChunkingUnitOfWork,
    FakeGetOCRJobUseCase,
)


def _ocr_region(
    *, text: str, region_type: str = "paragraph", page_number: int = 1, reading_order: int = 0
) -> SimpleNamespace:
    return SimpleNamespace(
        text=text,
        region_type=region_type,
        page_number=page_number,
        reading_order=reading_order,
        engine_used="tesseract",
    )


async def test_process_job_creates_chunks_and_completes_the_job() -> None:
    uow = FakeChunkingUnitOfWork()
    owner = uuid4()
    job = ProcessingJob(ocr_job_id=uuid4(), created_by=owner)
    await uow.jobs.add(job)

    regions = [
        _ocr_region(text="Chapter 1", region_type="heading", reading_order=0),
        _ocr_region(text="Body content for chapter one.", reading_order=1),
    ]
    ocr_use_case = FakeGetOCRJobUseCase(status="completed", regions=regions)
    use_case = ProcessChunkingJobUseCase(uow, ocr_use_case)

    await use_case.execute(job.id)

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.status == ProcessingStatus.COMPLETED
    assert updated.chunks_created == 2

    chunks = await uow.chunks.list_for_job(job.id)
    assert len(chunks) == 2
    assert chunks[0].sequence_number == 0
    assert chunks[1].sequence_number == 1
    assert chunks[1].parent_chunk_id == chunks[0].id

    metadata = await uow.chunk_metadata.list_for_job(job.id)
    assert metadata[chunks[0].id].chunk_type == ChunkType.HEADING
    assert metadata[chunks[1].id].chunk_type == ChunkType.PARAGRAPH

    relations = await uow.chunk_relations.list_for_chunk(chunks[0].id)
    assert len(relations) == 1


async def test_process_job_marks_degraded_when_source_ocr_job_is_degraded() -> None:
    uow = FakeChunkingUnitOfWork()
    owner = uuid4()
    job = ProcessingJob(ocr_job_id=uuid4(), created_by=owner)
    await uow.jobs.add(job)

    regions = [_ocr_region(text="Some body text.")]
    ocr_use_case = FakeGetOCRJobUseCase(status="degraded", regions=regions)
    use_case = ProcessChunkingJobUseCase(uow, ocr_use_case)

    await use_case.execute(job.id)

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.status == ProcessingStatus.DEGRADED


async def test_process_job_records_failure_when_source_becomes_unready() -> None:
    uow = FakeChunkingUnitOfWork()
    owner = uuid4()
    job = ProcessingJob(ocr_job_id=uuid4(), created_by=owner, max_retries=1)
    await uow.jobs.add(job)

    ocr_use_case = FakeGetOCRJobUseCase(status="processing", regions=[])
    use_case = ProcessChunkingJobUseCase(uow, ocr_use_case)

    await use_case.execute(job.id)

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.status == ProcessingStatus.FAILED
    assert updated.retry_count == 1


async def test_process_job_ignores_a_cancelled_job() -> None:
    uow = FakeChunkingUnitOfWork()
    owner = uuid4()
    job = ProcessingJob(ocr_job_id=uuid4(), created_by=owner)
    job.cancel()
    await uow.jobs.add(job)

    ocr_use_case = FakeGetOCRJobUseCase(status="completed", regions=[])
    use_case = ProcessChunkingJobUseCase(uow, ocr_use_case)

    await use_case.execute(job.id)

    assert ocr_use_case.calls == []
    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.status == ProcessingStatus.QUEUED
