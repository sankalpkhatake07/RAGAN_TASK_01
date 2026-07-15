"""FastAPI `Depends` providers for the workflow module.

The compiled graph is rebuilt fresh per request (mirroring `app.modules.
retrieval.api.dependencies.get_pipeline`'s pattern: cheap to construct,
its component use cases only hold `container.db_session_factory`
references so a fresh build never holds a stale session open across
requests) — except the `CircuitBreaker`, which is deliberately the one
piece read from `Container` as a process-wide singleton, since breaker
state has to outlive a single request to mean anything.
"""

from typing import Annotated

from fastapi import Depends

from app.api.dependencies import get_container
from app.core.container import Container
from app.modules.ai_platform.application.use_cases.resolve_active_model_use_case import (
    ResolveActiveModelForCapabilityUseCase,
)
from app.modules.ai_platform.infrastructure.unit_of_work import AIPlatformUnitOfWork
from app.modules.chunking.application.use_cases.get_chunks_by_ids_use_case import (
    GetChunksByIdsUseCase,
)
from app.modules.chunking.application.use_cases.search_use_case import SearchChunksByKeywordUseCase
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork
from app.modules.embedding.application.use_cases.embed_query_use_case import EmbedQueryUseCase
from app.modules.embedding.infrastructure.providers.provider_factory import build_provider
from app.modules.embedding.infrastructure.unit_of_work import EmbeddingUnitOfWork
from app.modules.retrieval.application.pipeline import HybridRetrievalPipeline
from app.modules.retrieval.application.use_cases.retrieve_context_use_case import (
    RetrieveContextUseCase,
)
from app.modules.retrieval.infrastructure.qdrant_search_client import QdrantSearchClient
from app.modules.retrieval.infrastructure.reranker_factory import build_reranker
from app.modules.retrieval.infrastructure.retrieval_cache import RetrievalCache
from app.modules.retrieval.infrastructure.unit_of_work import RetrievalUnitOfWork
from app.modules.workflow.application.use_cases.cancel_workflow_execution_use_case import (
    CancelWorkflowExecutionUseCase,
)
from app.modules.workflow.application.use_cases.execute_workflow_use_case import (
    ExecuteWorkflowUseCase,
)
from app.modules.workflow.application.use_cases.get_execution_trace_use_case import (
    GetExecutionTraceUseCase,
)
from app.modules.workflow.application.use_cases.get_workflow_execution_use_case import (
    GetWorkflowExecutionUseCase,
)
from app.modules.workflow.application.use_cases.list_workflow_executions_use_case import (
    ListWorkflowExecutionsUseCase,
)
from app.modules.workflow.application.use_cases.resume_workflow_execution_use_case import (
    ResumeWorkflowExecutionUseCase,
)
from app.modules.workflow.infrastructure.graph_builder import (
    CompiledWorkflowGraph,
    WorkflowGraphBuilder,
)
from app.modules.workflow.infrastructure.node_registry import NodeDependencies
from app.modules.workflow.infrastructure.unit_of_work import WorkflowUnitOfWork

ContainerDep = Annotated[Container, Depends(get_container)]


def get_workflow_uow(container: ContainerDep) -> WorkflowUnitOfWork:
    return WorkflowUnitOfWork(container.db_session_factory)


WorkflowUowDep = Annotated[WorkflowUnitOfWork, Depends(get_workflow_uow)]


def _build_retrieval_pipeline(container: Container) -> HybridRetrievalPipeline:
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


def get_compiled_graph(container: ContainerDep) -> CompiledWorkflowGraph:
    pipeline = _build_retrieval_pipeline(container)
    retrieve_context_use_case = RetrieveContextUseCase(pipeline)
    resolve_active_model_use_case = ResolveActiveModelForCapabilityUseCase(
        AIPlatformUnitOfWork(container.db_session_factory)
    )

    builder = WorkflowGraphBuilder(
        circuit_breaker=container.workflow_circuit_breaker,
        max_retries=container.settings.workflow_node_max_retries,
        timeout_seconds=container.settings.workflow_node_timeout_seconds,
    )
    return builder.build(
        NodeDependencies(
            retrieve_context=retrieve_context_use_case.execute,
            resolve_active_model=resolve_active_model_use_case.execute,
        )
    )


CompiledGraphDep = Annotated[CompiledWorkflowGraph, Depends(get_compiled_graph)]


def get_execute_workflow_use_case(
    uow: WorkflowUowDep, compiled_graph: CompiledGraphDep
) -> ExecuteWorkflowUseCase:
    return ExecuteWorkflowUseCase(uow, compiled_graph)


def get_get_workflow_execution_use_case(uow: WorkflowUowDep) -> GetWorkflowExecutionUseCase:
    return GetWorkflowExecutionUseCase(uow)


def get_list_workflow_executions_use_case(uow: WorkflowUowDep) -> ListWorkflowExecutionsUseCase:
    return ListWorkflowExecutionsUseCase(uow)


def get_cancel_workflow_execution_use_case(
    uow: WorkflowUowDep,
) -> CancelWorkflowExecutionUseCase:
    return CancelWorkflowExecutionUseCase(uow)


def get_resume_workflow_execution_use_case(
    uow: WorkflowUowDep,
    executor: Annotated[ExecuteWorkflowUseCase, Depends(get_execute_workflow_use_case)],
) -> ResumeWorkflowExecutionUseCase:
    return ResumeWorkflowExecutionUseCase(uow, executor)


def get_get_execution_trace_use_case(uow: WorkflowUowDep) -> GetExecutionTraceUseCase:
    return GetExecutionTraceUseCase(uow)
