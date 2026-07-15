"""FastAPI `Depends` providers for the embedding module. Mirrors
`app.modules.chunking.api.dependencies`.
"""

from typing import Annotated

from fastapi import Depends

from app.api.dependencies import get_container, get_queue_port
from app.core.container import Container
from app.domain.ports.queue_port import QueuePort
from app.modules.chunking.application.use_cases.get_use_case import GetProcessingJobUseCase
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork
from app.modules.embedding.application.use_cases.cancel_use_case import CancelEmbeddingJobUseCase
from app.modules.embedding.application.use_cases.collection_stats_use_case import (
    CollectionStatsUseCase,
)
from app.modules.embedding.application.use_cases.delete_embeddings_use_case import (
    DeleteEmbeddingsUseCase,
)
from app.modules.embedding.application.use_cases.get_use_case import GetEmbeddingJobUseCase
from app.modules.embedding.application.use_cases.list_use_case import ListEmbeddingJobsUseCase
from app.modules.embedding.application.use_cases.reindex_use_case import ReindexUseCase
from app.modules.embedding.application.use_cases.retry_use_case import RetryEmbeddingJobUseCase
from app.modules.embedding.application.use_cases.submit_use_case import SubmitEmbeddingJobUseCase
from app.modules.embedding.infrastructure.qdrant_collection_manager import QdrantCollectionManager
from app.modules.embedding.infrastructure.unit_of_work import EmbeddingUnitOfWork

ContainerDep = Annotated[Container, Depends(get_container)]


def get_embedding_uow(container: ContainerDep) -> EmbeddingUnitOfWork:
    return EmbeddingUnitOfWork(container.db_session_factory)


EmbeddingUowDep = Annotated[EmbeddingUnitOfWork, Depends(get_embedding_uow)]


QueueDep = Annotated[QueuePort, Depends(get_queue_port)]


def get_chunking_get_use_case(container: ContainerDep) -> GetProcessingJobUseCase:
    return GetProcessingJobUseCase(ChunkingUnitOfWork(container.db_session_factory))


ChunkingGetUseCaseDep = Annotated[GetProcessingJobUseCase, Depends(get_chunking_get_use_case)]


def get_qdrant_manager(container: ContainerDep) -> QdrantCollectionManager:
    return QdrantCollectionManager(container.qdrant_client)


QdrantManagerDep = Annotated[QdrantCollectionManager, Depends(get_qdrant_manager)]


def get_submit_use_case(
    uow: EmbeddingUowDep,
    chunking_get_use_case: ChunkingGetUseCaseDep,
    queue: QueueDep,
    container: ContainerDep,
) -> SubmitEmbeddingJobUseCase:
    return SubmitEmbeddingJobUseCase(uow, chunking_get_use_case, queue, container.settings)


def get_get_use_case(uow: EmbeddingUowDep) -> GetEmbeddingJobUseCase:
    return GetEmbeddingJobUseCase(uow)


def get_list_use_case(uow: EmbeddingUowDep) -> ListEmbeddingJobsUseCase:
    return ListEmbeddingJobsUseCase(uow)


def get_cancel_use_case(uow: EmbeddingUowDep) -> CancelEmbeddingJobUseCase:
    return CancelEmbeddingJobUseCase(uow)


def get_retry_use_case(uow: EmbeddingUowDep, queue: QueueDep) -> RetryEmbeddingJobUseCase:
    return RetryEmbeddingJobUseCase(uow, queue)


def get_reindex_use_case(
    uow: EmbeddingUowDep,
    chunking_get_use_case: ChunkingGetUseCaseDep,
    qdrant_manager: QdrantManagerDep,
    queue: QueueDep,
    container: ContainerDep,
) -> ReindexUseCase:
    return ReindexUseCase(uow, chunking_get_use_case, qdrant_manager, queue, container.settings)


def get_delete_embeddings_use_case(
    uow: EmbeddingUowDep,
    chunking_get_use_case: ChunkingGetUseCaseDep,
    qdrant_manager: QdrantManagerDep,
) -> DeleteEmbeddingsUseCase:
    return DeleteEmbeddingsUseCase(uow, chunking_get_use_case, qdrant_manager)


def get_collection_stats_use_case(
    uow: EmbeddingUowDep, qdrant_manager: QdrantManagerDep
) -> CollectionStatsUseCase:
    return CollectionStatsUseCase(uow, qdrant_manager)
