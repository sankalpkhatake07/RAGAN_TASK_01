"""Unit tests for `CollectionStatsUseCase`."""

import pytest

from app.modules.embedding.application.dtos import CollectionStatsRequest
from app.modules.embedding.application.use_cases.collection_stats_use_case import (
    CollectionStatsUseCase,
)
from app.modules.embedding.domain.entities import EmbeddingVersion
from app.modules.embedding.domain.enums import EmbeddingProvider
from app.modules.embedding.domain.exceptions import EmbeddingVersionNotFoundError
from app.modules.embedding.infrastructure.qdrant_collection_manager import CollectionStats
from tests.unit.modules.embedding.application.fakes import (
    FakeEmbeddingUnitOfWork,
    FakeQdrantCollectionManager,
)


async def test_collection_stats_uses_the_active_version_by_default() -> None:
    uow = FakeEmbeddingUnitOfWork()
    version = EmbeddingVersion(
        provider=EmbeddingProvider.HASHING, model_name="m", dimension=4, is_active=True
    )
    await uow.versions.add(version)

    qdrant_manager = FakeQdrantCollectionManager()
    qdrant_manager.stats_by_collection[version.collection_name] = CollectionStats(
        points_count=10, vectors_count=10, status="green"
    )

    use_case = CollectionStatsUseCase(uow, qdrant_manager)
    result = await use_case.execute(CollectionStatsRequest())

    assert result.embedding_version_id == version.id
    assert result.points_count == 10
    assert result.status == "green"


async def test_collection_stats_returns_none_counts_for_a_not_yet_created_collection() -> None:
    uow = FakeEmbeddingUnitOfWork()
    version = EmbeddingVersion(
        provider=EmbeddingProvider.HASHING, model_name="m", dimension=4, is_active=True
    )
    await uow.versions.add(version)

    use_case = CollectionStatsUseCase(uow, FakeQdrantCollectionManager())
    result = await use_case.execute(CollectionStatsRequest())

    assert result.points_count is None


async def test_collection_stats_raises_when_no_version_matches() -> None:
    uow = FakeEmbeddingUnitOfWork()
    use_case = CollectionStatsUseCase(uow, FakeQdrantCollectionManager())

    with pytest.raises(EmbeddingVersionNotFoundError):
        await use_case.execute(CollectionStatsRequest())
