"""Collection Statistics (design explanation §5) — real Qdrant collection
info (points/vectors count, status) for a given (or the active)
embedding version."""

from app.application.use_case import UseCase
from app.modules.embedding.application.dtos import CollectionStatsRequest, CollectionStatsResult
from app.modules.embedding.domain.exceptions import EmbeddingVersionNotFoundError
from app.modules.embedding.infrastructure.qdrant_collection_manager import QdrantCollectionManager
from app.modules.embedding.infrastructure.unit_of_work import EmbeddingUnitOfWork


class CollectionStatsUseCase(UseCase[CollectionStatsRequest, CollectionStatsResult]):
    def __init__(self, uow: EmbeddingUnitOfWork, qdrant_manager: QdrantCollectionManager) -> None:
        self._uow = uow
        self._qdrant_manager = qdrant_manager

    async def execute(self, request: CollectionStatsRequest) -> CollectionStatsResult:
        async with self._uow:
            if request.embedding_version_id is not None:
                version = await self._uow.versions.get_by_id(request.embedding_version_id)
            else:
                version = await self._uow.versions.get_active()

            if version is None:
                raise EmbeddingVersionNotFoundError("No matching embedding version found")

        stats = await self._qdrant_manager.get_collection_stats(version.collection_name)

        return CollectionStatsResult(
            embedding_version_id=version.id,
            collection_name=version.collection_name,
            provider=version.provider.value,
            model_name=version.model_name,
            dimension=version.dimension,
            points_count=stats.points_count if stats else None,
            vectors_count=stats.vectors_count if stats else None,
            status=stats.status if stats else None,
        )
