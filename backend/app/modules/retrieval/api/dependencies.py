"""FastAPI `Depends` providers for the retrieval module.

Unlike every prior module, retrieval has no `QueuePort`/background-worker
wiring — it's a synchronous, query-time module — but otherwise follows
the identical per-request construction pattern `app.modules.chunking.api.
dependencies`/`app.modules.embedding.api.dependencies` established.
"""

from typing import Annotated

from fastapi import Depends

from app.api.dependencies import get_container
from app.core.container import Container
from app.modules.chunking.application.use_cases.get_chunks_by_ids_use_case import (
    GetChunksByIdsUseCase,
)
from app.modules.chunking.application.use_cases.search_use_case import SearchChunksByKeywordUseCase
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork
from app.modules.embedding.application.use_cases.embed_query_use_case import EmbedQueryUseCase
from app.modules.embedding.infrastructure.providers.provider_factory import build_provider
from app.modules.embedding.infrastructure.unit_of_work import EmbeddingUnitOfWork
from app.modules.retrieval.application.pipeline import HybridRetrievalPipeline
from app.modules.retrieval.application.use_cases.debug_retrieval_use_case import (
    DebugRetrievalUseCase,
)
from app.modules.retrieval.application.use_cases.retrieve_context_use_case import (
    RetrieveContextUseCase,
)
from app.modules.retrieval.application.use_cases.search_statistics_use_case import (
    SearchStatisticsUseCase,
)
from app.modules.retrieval.application.use_cases.search_use_case import SearchUseCase
from app.modules.retrieval.infrastructure.qdrant_search_client import QdrantSearchClient
from app.modules.retrieval.infrastructure.reranker_factory import build_reranker
from app.modules.retrieval.infrastructure.retrieval_cache import RetrievalCache
from app.modules.retrieval.infrastructure.unit_of_work import RetrievalUnitOfWork

ContainerDep = Annotated[Container, Depends(get_container)]


def get_retrieval_uow(container: ContainerDep) -> RetrievalUnitOfWork:
    return RetrievalUnitOfWork(container.db_session_factory)


def get_pipeline(container: ContainerDep) -> HybridRetrievalPipeline:
    embed_query_use_case = EmbedQueryUseCase(
        EmbeddingUnitOfWork(container.db_session_factory), build_provider, container.settings
    )
    qdrant_search_client = QdrantSearchClient(container.qdrant_client)
    chunking_search_use_case = SearchChunksByKeywordUseCase(
        ChunkingUnitOfWork(container.db_session_factory)
    )
    get_chunks_by_ids_use_case = GetChunksByIdsUseCase(
        ChunkingUnitOfWork(container.db_session_factory)
    )
    reranker = build_reranker(container.settings)
    cache = RetrievalCache(
        container.redis_client, ttl_seconds=container.settings.retrieval_cache_ttl_seconds
    )

    return HybridRetrievalPipeline(
        RetrievalUnitOfWork(container.db_session_factory),
        embed_query_use_case,
        qdrant_search_client,
        chunking_search_use_case,
        get_chunks_by_ids_use_case,
        reranker,
        cache,
        container.settings,
    )


PipelineDep = Annotated[HybridRetrievalPipeline, Depends(get_pipeline)]


def get_search_use_case(pipeline: PipelineDep) -> SearchUseCase:
    return SearchUseCase(pipeline)


def get_retrieve_context_use_case(pipeline: PipelineDep) -> RetrieveContextUseCase:
    return RetrieveContextUseCase(pipeline)


def get_debug_retrieval_use_case(
    uow: Annotated[RetrievalUnitOfWork, Depends(get_retrieval_uow)],
) -> DebugRetrievalUseCase:
    return DebugRetrievalUseCase(uow)


def get_search_statistics_use_case(
    uow: Annotated[RetrievalUnitOfWork, Depends(get_retrieval_uow)],
) -> SearchStatisticsUseCase:
    return SearchStatisticsUseCase(uow)
