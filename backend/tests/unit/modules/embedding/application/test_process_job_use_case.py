"""Unit tests for `ProcessEmbeddingJobUseCase` against in-memory fakes."""

from types import SimpleNamespace
from uuid import uuid4

from app.domain.enums import ProcessingStatus
from app.modules.embedding.application.use_cases.process_job_use_case import (
    ProcessEmbeddingJobUseCase,
)
from app.modules.embedding.domain.entities import EmbeddingJob, EmbeddingVersion
from app.modules.embedding.domain.enums import EmbeddingProvider
from tests.unit.modules.embedding.application.fakes import (
    FakeEmbeddingProvider,
    FakeEmbeddingUnitOfWork,
    FakeGetProcessingJobUseCase,
    FakeQdrantCollectionManager,
)


def _chunk(*, content: str = "some chunk text", content_hash: str | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        processing_job_id=uuid4(),
        parent_chunk_id=None,
        content=content,
        content_hash=content_hash or content,
        sequence_number=0,
        document_sequence=0,
        metadata=None,
    )


async def _setup(status: str = "completed", chunks: list | None = None):
    uow = FakeEmbeddingUnitOfWork()
    version = EmbeddingVersion(
        provider=EmbeddingProvider.HASHING, model_name="hashing-trick-v1", dimension=4
    )
    await uow.versions.add(version)

    owner = uuid4()
    job = EmbeddingJob(processing_job_id=uuid4(), embedding_version_id=version.id, created_by=owner)
    await uow.jobs.add(job)

    chunking_use_case = FakeGetProcessingJobUseCase(status=status, chunks=chunks or [])
    provider = FakeEmbeddingProvider(dimension=4)
    qdrant_manager = FakeQdrantCollectionManager()
    use_case = ProcessEmbeddingJobUseCase(
        uow, chunking_use_case, provider, qdrant_manager, batch_size=2
    )
    return uow, job, version, chunking_use_case, provider, qdrant_manager, use_case


async def test_process_job_embeds_every_chunk_and_completes() -> None:
    chunks = [_chunk(content=f"chunk {i}", content_hash=f"hash-{i}") for i in range(3)]
    uow, job, version, _, provider, qdrant_manager, use_case = await _setup(chunks=chunks)

    await use_case.execute(job.id)

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.status == ProcessingStatus.COMPLETED
    assert updated.embedded_count == 3
    assert updated.skipped_count == 0

    embeddings = await uow.embeddings.list_for_job(job.id)
    assert len(embeddings) == 3
    assert qdrant_manager.ensured_collections == [(version.collection_name, 4)]
    # batch_size=2 -> two upsert calls for 3 chunks (2 + 1)
    assert len(qdrant_manager.upserts) == 2


async def test_process_job_marks_degraded_when_source_is_degraded() -> None:
    chunks = [_chunk()]
    uow, job, _, _, _, _, use_case = await _setup(status="degraded", chunks=chunks)

    await use_case.execute(job.id)

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.status == ProcessingStatus.DEGRADED


async def test_process_job_skips_chunks_already_embedded_under_the_version() -> None:
    chunk = _chunk(content_hash="dup-hash")
    uow, job, version, _, provider, _, use_case = await _setup(chunks=[chunk])

    await use_case.execute(job.id)
    assert provider.calls == [[chunk.content]]

    # A second job over the same chunk (same content_hash, same version)
    # must not call the provider again — incremental dedup by chunk_id.
    second_job = EmbeddingJob(
        processing_job_id=job.processing_job_id,
        embedding_version_id=version.id,
        created_by=job.created_by,
    )
    await uow.jobs.add(second_job)
    use_case._chunking_get_use_case = FakeGetProcessingJobUseCase(chunks=[chunk])  # noqa: SLF001

    await use_case.execute(second_job.id)

    updated = await uow.jobs.get_by_id(second_job.id)
    assert updated is not None
    assert updated.embedded_count == 0
    assert updated.skipped_count == 1
    assert provider.calls == [[chunk.content]]  # unchanged — no second call


async def test_process_job_reuses_vector_for_duplicate_content_across_chunks() -> None:
    first_chunk = _chunk(content="same content", content_hash="shared-hash")
    second_chunk = _chunk(content="same content", content_hash="shared-hash")
    uow, job, _, _, provider, _, use_case = await _setup(chunks=[first_chunk, second_chunk])

    await use_case.execute(job.id)

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.embedded_count == 2
    # Only one provider call for the fresh chunk in the batch — the
    # second, duplicate-content chunk reuses the first's vector.
    assert len(provider.calls) == 1
    assert provider.calls[0] == ["same content"]


async def test_process_job_records_failure_when_source_becomes_unready() -> None:
    uow, job, _, _, _, _, use_case = await _setup(status="processing", chunks=[])
    job.max_retries = 1
    await uow.jobs.save(job)

    await use_case.execute(job.id)

    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.status == ProcessingStatus.FAILED
    assert updated.retry_count == 1


async def test_process_job_ignores_a_cancelled_job() -> None:
    uow, job, _, chunking_use_case, _, _, use_case = await _setup(chunks=[_chunk()])
    job.cancel()
    await uow.jobs.save(job)

    await use_case.execute(job.id)

    assert chunking_use_case.calls == []
    updated = await uow.jobs.get_by_id(job.id)
    assert updated is not None
    assert updated.status == ProcessingStatus.QUEUED
