"""FastAPI `Depends` providers for the LLM Gateway module.

`ProviderRouter`/`RetryEngine` are rebuilt fresh per request (mirroring
`workflow.api.dependencies.get_compiled_graph`'s pattern) except the
`CircuitBreaker`/`ProviderHealthTracker`, which are process-wide
singletons read from `Container` — their whole purpose requires state
that outlives a single request.
"""

from typing import Annotated

from fastapi import Depends

from app.api.dependencies import get_container
from app.core.container import Container
from app.modules.ai_platform.application.use_cases.list_active_models_use_case import (
    ListActiveModelVersionsForCapabilityUseCase,
)
from app.modules.ai_platform.infrastructure.unit_of_work import AIPlatformUnitOfWork
from app.modules.llm_gateway.application.router import ProviderRouter
from app.modules.llm_gateway.application.use_cases.generate_completion_use_case import (
    GenerateCompletionUseCase,
)
from app.modules.llm_gateway.application.use_cases.get_usage_stats_use_case import (
    GetUsageStatsUseCase,
)
from app.modules.llm_gateway.application.use_cases.list_request_logs_use_case import (
    ListRequestLogsUseCase,
)
from app.modules.llm_gateway.application.use_cases.stream_completion_use_case import (
    StreamCompletionUseCase,
)
from app.modules.llm_gateway.infrastructure.providers.provider_factory import build_provider
from app.modules.llm_gateway.infrastructure.response_cache import LLMResponseCache
from app.modules.llm_gateway.infrastructure.retry_engine import RetryEngine
from app.modules.llm_gateway.infrastructure.unit_of_work import LLMGatewayUnitOfWork

ContainerDep = Annotated[Container, Depends(get_container)]


def get_llm_gateway_uow(container: ContainerDep) -> LLMGatewayUnitOfWork:
    return LLMGatewayUnitOfWork(container.db_session_factory)


LLMGatewayUowDep = Annotated[LLMGatewayUnitOfWork, Depends(get_llm_gateway_uow)]


def get_provider_router(container: ContainerDep) -> ProviderRouter:
    list_active_models = ListActiveModelVersionsForCapabilityUseCase(
        AIPlatformUnitOfWork(container.db_session_factory)
    )
    priority_order = [
        p.strip() for p in container.settings.llm_gateway_provider_priority_order.split(",")
    ]
    return ProviderRouter(
        list_active_models, container.llm_provider_health_tracker, priority_order=priority_order
    )


ProviderRouterDep = Annotated[ProviderRouter, Depends(get_provider_router)]


def get_retry_engine(container: ContainerDep) -> RetryEngine:
    return RetryEngine(
        circuit_breaker=container.llm_provider_circuit_breaker,
        health_tracker=container.llm_provider_health_tracker,
        max_retries=container.settings.llm_gateway_max_retries,
    )


RetryEngineDep = Annotated[RetryEngine, Depends(get_retry_engine)]


def get_response_cache(container: ContainerDep) -> LLMResponseCache:
    return LLMResponseCache(
        container.redis_client, ttl_seconds=container.settings.llm_gateway_cache_ttl_seconds
    )


ResponseCacheDep = Annotated[LLMResponseCache, Depends(get_response_cache)]


def get_generate_completion_use_case(
    uow: LLMGatewayUowDep,
    router: ProviderRouterDep,
    retry_engine: RetryEngineDep,
    cache: ResponseCacheDep,
    container: ContainerDep,
) -> GenerateCompletionUseCase:
    return GenerateCompletionUseCase(
        uow,
        router,
        retry_engine,
        cache,
        build_provider,
        container.settings,
        max_fallback_attempts=container.settings.llm_gateway_max_fallback_attempts,
    )


def get_stream_completion_use_case(
    uow: LLMGatewayUowDep, router: ProviderRouterDep, container: ContainerDep
) -> StreamCompletionUseCase:
    return StreamCompletionUseCase(
        uow,
        router,
        build_provider,
        container.settings,
        max_fallback_attempts=container.settings.llm_gateway_max_fallback_attempts,
    )


def get_usage_stats_use_case(uow: LLMGatewayUowDep) -> GetUsageStatsUseCase:
    return GetUsageStatsUseCase(uow)


def get_list_request_logs_use_case(uow: LLMGatewayUowDep) -> ListRequestLogsUseCase:
    return ListRequestLogsUseCase(uow)
