"""Repository-level integration tests against a real Postgres (every
migration applied) — CODING_STANDARDS.md §8.
"""

from uuid import uuid4

from app.core.config import get_settings
from app.domain.enums import ProcessingStatus
from app.infrastructure.db.session import create_engine, create_session_factory
from app.modules.embedding.domain.entities import Embedding, EmbeddingJob, EmbeddingVersion
from app.modules.embedding.domain.enums import EmbeddingProvider
from app.modules.embedding.infrastructure.unit_of_work import EmbeddingUnitOfWork


def _version(**overrides: object) -> EmbeddingVersion:
    defaults: dict[str, object] = {
        "provider": EmbeddingProvider.HASHING,
        "model_name": "hashing-trick-v1",
        "dimension": 384,
    }
    defaults.update(overrides)
    return EmbeddingVersion(**defaults)  # type: ignore[arg-type]


async def test_version_round_trips_and_get_active(_migrated_database: None) -> None:  # noqa: ANN001
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    # The session-scoped Postgres container is shared across every
    # integration test — an earlier test may already have bootstrapped a
    # default active version (`get_or_create_active_version`). Deactivate
    # it first so this test's own version is unambiguously the sole
    # active row `get_active()` can return.
    async with EmbeddingUnitOfWork(session_factory) as uow:
        existing_active = await uow.versions.get_active()
        if existing_active is not None:
            existing_active.is_active = False
            await uow.versions.save(existing_active)
            await uow.commit()

    version = _version(is_active=True)
    async with EmbeddingUnitOfWork(session_factory) as uow:
        await uow.versions.add(version)
        await uow.commit()

    async with EmbeddingUnitOfWork(session_factory) as uow:
        active = await uow.versions.get_active()
        assert active is not None
        assert active.id == version.id
        assert active.provider == EmbeddingProvider.HASHING

    await engine.dispose()


async def test_only_one_version_can_be_the_returned_active_row(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    async with EmbeddingUnitOfWork(session_factory) as uow:
        existing_active = await uow.versions.get_active()
        if existing_active is not None:
            existing_active.is_active = False
            await uow.versions.save(existing_active)
            await uow.commit()

    first = _version(is_active=True, model_name=f"m-{uuid4()}")
    async with EmbeddingUnitOfWork(session_factory) as uow:
        await uow.versions.add(first)
        first.is_active = False
        await uow.versions.save(first)
        second = _version(is_active=True, model_name=f"m-{uuid4()}")
        await uow.versions.add(second)
        await uow.commit()

    async with EmbeddingUnitOfWork(session_factory) as uow:
        active = await uow.versions.get_active()
        assert active is not None
        assert active.id == second.id

    await engine.dispose()


async def test_job_round_trips_and_save_persists_mutations(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    async with EmbeddingUnitOfWork(session_factory) as uow:
        version = await uow.versions.add(_version())
        job = EmbeddingJob(
            processing_job_id=uuid4(), embedding_version_id=version.id, created_by=uuid4()
        )
        await uow.jobs.add(job)
        await uow.commit()

    async with EmbeddingUnitOfWork(session_factory) as uow:
        fetched = await uow.jobs.get_by_id_for_tenant(job.id, tenant_id=None)
        assert fetched is not None
        fetched.start_processing(total_chunks=5)
        fetched.complete(embedded_count=4, skipped_count=1, degraded=False)
        await uow.jobs.save(fetched)
        await uow.commit()

    async with EmbeddingUnitOfWork(session_factory) as uow:
        refetched = await uow.jobs.get_by_id(job.id)
        assert refetched is not None
        assert refetched.status == ProcessingStatus.COMPLETED
        assert refetched.embedded_count == 4
        assert refetched.skipped_count == 1

    await engine.dispose()


async def test_embedding_dedup_lookups(_migrated_database: None) -> None:  # noqa: ANN001
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    async with EmbeddingUnitOfWork(session_factory) as uow:
        version = await uow.versions.add(_version())
        job = EmbeddingJob(
            processing_job_id=uuid4(), embedding_version_id=version.id, created_by=uuid4()
        )
        await uow.jobs.add(job)

        chunk_id = uuid4()
        embedding = Embedding(
            chunk_id=chunk_id,
            embedding_job_id=job.id,
            embedding_version_id=version.id,
            qdrant_point_id=uuid4(),
            content_hash="shared-hash",
            vector_checksum="checksum",
            vector_dimension=384,
            vector_norm=1.0,
        )
        await uow.embeddings.add_many([embedding])
        await uow.commit()

    async with EmbeddingUnitOfWork(session_factory) as uow:
        by_chunk = await uow.embeddings.get_by_chunk_and_version(
            chunk_id, embedding_version_id=version.id
        )
        assert by_chunk is not None
        assert by_chunk.id == embedding.id

        by_hash = await uow.embeddings.get_by_content_hash_and_version(
            "shared-hash", embedding_version_id=version.id
        )
        assert by_hash is not None
        assert by_hash.id == embedding.id

        for_processing_job = await uow.embeddings.list_for_processing_job(job.processing_job_id)
        assert [e.id for e in for_processing_job] == [embedding.id]

        await uow.embeddings.delete_many([embedding.id])
        await uow.commit()

    async with EmbeddingUnitOfWork(session_factory) as uow:
        assert await uow.embeddings.get_by_id(embedding.id) is None

    await engine.dispose()
