"""Integration tests for `ChunkRepository.search_by_keywords`/
`list_by_ids` — Milestone 7's real PostgreSQL full-text search, requires
the `ix_chunks_content_fts` GIN index from `0006_chunk_fulltext_search`.
"""

from uuid import uuid4

from app.core.config import get_settings
from app.infrastructure.db.session import create_engine, create_session_factory
from app.modules.chunking.domain.entities import Chunk, ChunkMetadata, ProcessingJob
from app.modules.chunking.domain.enums import ChunkType
from app.modules.chunking.domain.ports.repositories import ChunkSearchFilters
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork


def _chunk(
    *, processing_job_id, content: str, content_hash: str | None = None, sequence_number: int = 0
) -> Chunk:
    return Chunk(
        processing_job_id=processing_job_id,
        sequence_number=sequence_number,
        document_sequence=sequence_number,
        content=content,
        content_hash=content_hash or content,
        estimated_tokens=len(content.split()),
        estimated_words=len(content.split()),
        estimated_characters=len(content),
    )


async def test_search_by_keywords_ranks_real_full_text_matches(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    async with ChunkingUnitOfWork(session_factory) as uow:
        job = await uow.jobs.add(ProcessingJob(ocr_job_id=uuid4(), created_by=uuid4()))
        matching = await uow.chunks.add(
            _chunk(
                processing_job_id=job.id,
                content="Photosynthesis is the process plants use to convert light into energy.",
                content_hash=f"m-{uuid4()}",
            )
        )
        unrelated = await uow.chunks.add(
            _chunk(
                processing_job_id=job.id,
                content="The mitochondria is the powerhouse of the cell.",
                content_hash=f"u-{uuid4()}",
                sequence_number=1,
            )
        )
        await uow.commit()

    async with ChunkingUnitOfWork(session_factory) as uow:
        results = await uow.chunks.search_by_keywords(
            "photosynthesis", filters=ChunkSearchFilters(), limit=10
        )

    result_ids = {chunk.id for chunk, _ in results}
    assert matching.id in result_ids
    assert unrelated.id not in result_ids

    await engine.dispose()


async def test_search_by_keywords_applies_metadata_filters(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    async with ChunkingUnitOfWork(session_factory) as uow:
        job = await uow.jobs.add(ProcessingJob(ocr_job_id=uuid4(), created_by=uuid4()))
        physics_chunk = await uow.chunks.add(
            _chunk(
                processing_job_id=job.id,
                content="Gravity is a force that attracts objects.",
                content_hash=f"p-{uuid4()}",
            )
        )
        await uow.chunk_metadata.add_many(
            [
                ChunkMetadata(
                    chunk_id=physics_chunk.id, chunk_type=ChunkType.PARAGRAPH, subject="Physics"
                )
            ]
        )
        chemistry_chunk = await uow.chunks.add(
            _chunk(
                processing_job_id=job.id,
                content="Gravity also matters in chemistry contexts occasionally.",
                content_hash=f"c-{uuid4()}",
                sequence_number=1,
            )
        )
        await uow.chunk_metadata.add_many(
            [
                ChunkMetadata(
                    chunk_id=chemistry_chunk.id, chunk_type=ChunkType.PARAGRAPH, subject="Chemistry"
                )
            ]
        )
        await uow.commit()

    async with ChunkingUnitOfWork(session_factory) as uow:
        results = await uow.chunks.search_by_keywords(
            "gravity", filters=ChunkSearchFilters(subject="Physics"), limit=10
        )

    result_ids = {chunk.id for chunk, _ in results}
    assert physics_chunk.id in result_ids
    assert chemistry_chunk.id not in result_ids

    await engine.dispose()


async def test_list_by_ids_hydrates_only_requested_chunks(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    async with ChunkingUnitOfWork(session_factory) as uow:
        job = await uow.jobs.add(ProcessingJob(ocr_job_id=uuid4(), created_by=uuid4()))
        first = await uow.chunks.add(
            _chunk(processing_job_id=job.id, content="first", content_hash=f"f-{uuid4()}")
        )
        await uow.chunks.add(
            _chunk(
                processing_job_id=job.id,
                content="second",
                content_hash=f"s-{uuid4()}",
                sequence_number=1,
            )
        )
        await uow.commit()

    async with ChunkingUnitOfWork(session_factory) as uow:
        results = await uow.chunks.list_by_ids([first.id])

    assert [c.id for c in results] == [first.id]

    await engine.dispose()
