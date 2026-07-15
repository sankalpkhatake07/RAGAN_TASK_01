"""Unit tests for `ReindexUseCase` and `DeleteEmbeddingsUseCase`."""

from uuid import uuid4

from app.core.config import Settings
from app.modules.embedding.application.dtos import DeleteEmbeddingsRequest, ReindexRequest
from app.modules.embedding.application.use_cases.delete_embeddings_use_case import (
    DeleteEmbeddingsUseCase,
)
from app.modules.embedding.application.use_cases.reindex_use_case import ReindexUseCase
from app.modules.embedding.domain.entities import Embedding, EmbeddingVersion
from app.modules.embedding.domain.enums import EmbeddingProvider
from app.modules.embedding.infrastructure.task_names import PROCESS_EMBEDDING_JOB_TASK
from tests.unit.modules.embedding.application.fakes import (
    FakeEmbeddingUnitOfWork,
    FakeGetProcessingJobUseCase,
    FakeQdrantCollectionManager,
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


async def test_reindex_deletes_stale_embeddings_under_the_target_version_first() -> None:
    uow = FakeEmbeddingUnitOfWork()
    version = EmbeddingVersion(
        provider=EmbeddingProvider.HASHING, model_name="m", dimension=4, is_active=True
    )
    await uow.versions.add(version)

    processing_job_id = uuid4()
    stale = Embedding(
        chunk_id=uuid4(),
        embedding_job_id=uuid4(),
        embedding_version_id=version.id,
        qdrant_point_id=uuid4(),
        content_hash="h",
        vector_checksum="c",
        vector_dimension=4,
        vector_norm=1.0,
    )
    await uow.embeddings.add(stale)
    # get_by_content_hash_and_version isn't used here; list_for_processing_job
    # returns every embedding in the fake repo regardless of job, which is
    # sufficient to exercise the stale-deletion path.

    qdrant_manager = FakeQdrantCollectionManager()
    queue = FakeQueuePort()
    use_case = ReindexUseCase(
        uow,
        FakeGetProcessingJobUseCase(status="completed"),
        qdrant_manager,
        queue,
        _settings(),
    )

    result = await use_case.execute(
        ReindexRequest(actor_id=uuid4(), tenant_id=None, processing_job_id=processing_job_id)
    )

    assert qdrant_manager.deleted == [(version.collection_name, [stale.qdrant_point_id])]
    assert await uow.embeddings.get_by_id(stale.id) is None
    assert queue.enqueued == [(PROCESS_EMBEDDING_JOB_TASK, {"embedding_job_id": str(result.id)})]


async def test_delete_embeddings_removes_points_across_every_version() -> None:
    uow = FakeEmbeddingUnitOfWork()
    version_a = EmbeddingVersion(provider=EmbeddingProvider.HASHING, model_name="a", dimension=4)
    version_b = EmbeddingVersion(provider=EmbeddingProvider.HASHING, model_name="b", dimension=4)
    await uow.versions.add(version_a)
    await uow.versions.add(version_b)

    embedding_a = Embedding(
        chunk_id=uuid4(),
        embedding_job_id=uuid4(),
        embedding_version_id=version_a.id,
        qdrant_point_id=uuid4(),
        content_hash="h1",
        vector_checksum="c1",
        vector_dimension=4,
        vector_norm=1.0,
    )
    embedding_b = Embedding(
        chunk_id=uuid4(),
        embedding_job_id=uuid4(),
        embedding_version_id=version_b.id,
        qdrant_point_id=uuid4(),
        content_hash="h2",
        vector_checksum="c2",
        vector_dimension=4,
        vector_norm=1.0,
    )
    await uow.embeddings.add(embedding_a)
    await uow.embeddings.add(embedding_b)

    qdrant_manager = FakeQdrantCollectionManager()
    use_case = DeleteEmbeddingsUseCase(
        uow, FakeGetProcessingJobUseCase(status="completed"), qdrant_manager
    )

    result = await use_case.execute(
        DeleteEmbeddingsRequest(actor_id=uuid4(), tenant_id=None, processing_job_id=uuid4())
    )

    assert result.deleted_count == 2
    deleted_collections = {collection for collection, _ in qdrant_manager.deleted}
    assert deleted_collections == {version_a.collection_name, version_b.collection_name}
    assert uow.embeddings.by_id == {}
    assert uow.audit_logs.entries[0].action == "embedding.embeddings_deleted"
