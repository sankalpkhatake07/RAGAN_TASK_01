"""Repository-level integration tests against a real Postgres (every
migration applied) — CODING_STANDARDS.md §8.
"""

from uuid import uuid4

from app.core.config import get_settings
from app.domain.enums import ProcessingStatus
from app.infrastructure.db.session import create_engine, create_session_factory
from app.modules.chunking.domain.entities import Chunk, ChunkMetadata, ChunkRelation, ProcessingJob
from app.modules.chunking.domain.enums import ChunkRelationType, ChunkType
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork


def _job(**overrides: object) -> ProcessingJob:
    defaults: dict[str, object] = {"ocr_job_id": uuid4(), "created_by": uuid4()}
    defaults.update(overrides)
    return ProcessingJob(**defaults)  # type: ignore[arg-type]


def _chunk(processing_job_id: object, sequence_number: int) -> Chunk:
    return Chunk(
        processing_job_id=processing_job_id,  # type: ignore[arg-type]
        sequence_number=sequence_number,
        document_sequence=sequence_number,
        content=f"chunk-{sequence_number}",
        content_hash=f"hash-{sequence_number}",
        estimated_tokens=1,
        estimated_words=1,
        estimated_characters=8,
    )


async def test_job_round_trips_through_postgres(_migrated_database: None) -> None:  # noqa: ANN001
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    job = _job()
    async with ChunkingUnitOfWork(session_factory) as uow:
        await uow.jobs.add(job)
        await uow.commit()

    async with ChunkingUnitOfWork(session_factory) as uow:
        fetched = await uow.jobs.get_by_id_for_tenant(job.id, tenant_id=None)
        assert fetched is not None
        assert fetched.ocr_job_id == job.ocr_job_id
        assert fetched.status == ProcessingStatus.QUEUED

    await engine.dispose()


async def test_job_save_persists_mutations(_migrated_database: None) -> None:  # noqa: ANN001
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    job = _job()
    async with ChunkingUnitOfWork(session_factory) as uow:
        await uow.jobs.add(job)
        await uow.commit()

    async with ChunkingUnitOfWork(session_factory) as uow:
        fetched = await uow.jobs.get_by_id(job.id)
        assert fetched is not None
        fetched.start_processing()
        fetched.complete(chunks_created=3, degraded=False)
        await uow.jobs.save(fetched)
        await uow.commit()

    async with ChunkingUnitOfWork(session_factory) as uow:
        refetched = await uow.jobs.get_by_id(job.id)
        assert refetched is not None
        assert refetched.status == ProcessingStatus.COMPLETED
        assert refetched.chunks_created == 3

    await engine.dispose()


async def test_get_latest_for_ocr_job_returns_the_most_recent_job(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    ocr_job_id = uuid4()
    first = _job(ocr_job_id=ocr_job_id)
    async with ChunkingUnitOfWork(session_factory) as uow:
        await uow.jobs.add(first)
        await uow.commit()

    second = _job(ocr_job_id=ocr_job_id)
    async with ChunkingUnitOfWork(session_factory) as uow:
        await uow.jobs.add(second)
        await uow.commit()

    async with ChunkingUnitOfWork(session_factory) as uow:
        latest = await uow.jobs.get_latest_for_ocr_job(ocr_job_id)
        assert latest is not None
        assert latest.id == second.id

    await engine.dispose()


async def test_chunks_persist_in_sequence_order_with_parent_child_link(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    job = _job()
    async with ChunkingUnitOfWork(session_factory) as uow:
        await uow.jobs.add(job)

        parent = _chunk(job.id, 0)
        child = _chunk(job.id, 1)
        child.parent_chunk_id = parent.id
        saved = await uow.chunks.add_many([parent, child])

        await uow.chunk_metadata.add_many(
            [
                ChunkMetadata(chunk_id=saved[0].id, chunk_type=ChunkType.HEADING),
                ChunkMetadata(chunk_id=saved[1].id, chunk_type=ChunkType.PARAGRAPH),
            ]
        )
        await uow.chunk_relations.add_many(
            [
                ChunkRelation(
                    from_chunk_id=parent.id,
                    to_chunk_id=child.id,
                    relation_type=ChunkRelationType.PARENT_CHILD,
                )
            ]
        )
        await uow.commit()

    async with ChunkingUnitOfWork(session_factory) as uow:
        chunks = await uow.chunks.list_for_job(job.id)
        assert [c.sequence_number for c in chunks] == [0, 1]
        assert chunks[1].parent_chunk_id == chunks[0].id

        children = await uow.chunks.list_children(parent.id)
        assert [c.id for c in children] == [child.id]

        metadata = await uow.chunk_metadata.list_for_job(job.id)
        assert metadata[parent.id].chunk_type == ChunkType.HEADING
        assert metadata[child.id].chunk_type == ChunkType.PARAGRAPH

        relations = await uow.chunk_relations.list_for_chunk(parent.id)
        assert len(relations) == 1
        assert relations[0].relation_type == ChunkRelationType.PARENT_CHILD

    await engine.dispose()
