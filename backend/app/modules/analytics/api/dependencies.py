"""FastAPI `Depends` providers for `analytics` — every use case is a
thin wrapper composed from another module's own published dependency
provider, reused directly rather than reconstructed (the same
composition-across-module-boundaries pattern `questions.api.dependencies`
established for its own, larger, dependency graph)."""

from typing import Annotated

from fastapi import Depends

from app.api.dependencies import get_container
from app.core.container import Container
from app.modules.ai_platform.api.dependencies import AIPlatformUowDep
from app.modules.ai_platform.application.use_cases.prompt_metrics_use_case import (
    GetPromptMetricsUseCase,
)
from app.modules.analytics.application.use_cases.dashboard_use_cases import (
    GetCostDashboardAnalyticsUseCase,
    GetEmbeddingStatisticsAnalyticsUseCase,
    GetLatencyAnalyticsUseCase,
    GetLLMUsageAnalyticsUseCase,
    GetMemoryMetricsAnalyticsUseCase,
    GetOCRAccuracyAnalyticsUseCase,
    GetPromptMetricsAnalyticsUseCase,
    GetQuestionStatisticsAnalyticsUseCase,
    GetResponseQualityAnalyticsUseCase,
    GetRetrievalMetricsAnalyticsUseCase,
)
from app.modules.embedding.api.dependencies import get_collection_stats_use_case
from app.modules.embedding.application.use_cases.collection_stats_use_case import (
    CollectionStatsUseCase,
)
from app.modules.llm_gateway.api.dependencies import get_usage_stats_use_case
from app.modules.llm_gateway.application.use_cases.get_usage_stats_use_case import (
    GetUsageStatsUseCase,
)
from app.modules.memory.application.use_cases.memory_metrics_use_case import (
    GetMemoryMetricsUseCase,
)
from app.modules.memory.infrastructure.unit_of_work import MemoryUnitOfWork
from app.modules.ocr.application.use_cases.accuracy_stats_use_case import (
    GetOCRAccuracyStatsUseCase,
)
from app.modules.ocr.infrastructure.unit_of_work import OCRUnitOfWork
from app.modules.questions.api.dependencies import QuestionsUowDep
from app.modules.questions.application.use_cases.statistics_use_cases import (
    GetQuestionStatisticsUseCase,
    GetResponseQualityUseCase,
)
from app.modules.retrieval.api.dependencies import get_search_statistics_use_case
from app.modules.retrieval.application.use_cases.search_statistics_use_case import (
    SearchStatisticsUseCase,
)

ContainerDep = Annotated[Container, Depends(get_container)]


def get_question_statistics_analytics_use_case(
    uow: QuestionsUowDep,
) -> GetQuestionStatisticsAnalyticsUseCase:
    return GetQuestionStatisticsAnalyticsUseCase(GetQuestionStatisticsUseCase(uow))


def get_response_quality_analytics_use_case(
    uow: QuestionsUowDep,
) -> GetResponseQualityAnalyticsUseCase:
    return GetResponseQualityAnalyticsUseCase(GetResponseQualityUseCase(uow))


def get_llm_usage_analytics_use_case(
    delegate: Annotated[GetUsageStatsUseCase, Depends(get_usage_stats_use_case)],
) -> GetLLMUsageAnalyticsUseCase:
    return GetLLMUsageAnalyticsUseCase(delegate)


def get_cost_dashboard_analytics_use_case(
    delegate: Annotated[GetUsageStatsUseCase, Depends(get_usage_stats_use_case)],
) -> GetCostDashboardAnalyticsUseCase:
    return GetCostDashboardAnalyticsUseCase(delegate)


def get_latency_analytics_use_case(
    llm_usage: Annotated[GetUsageStatsUseCase, Depends(get_usage_stats_use_case)],
    search_stats: Annotated[SearchStatisticsUseCase, Depends(get_search_statistics_use_case)],
) -> GetLatencyAnalyticsUseCase:
    return GetLatencyAnalyticsUseCase(llm_usage, search_stats)


def get_ocr_accuracy_analytics_use_case(container: ContainerDep) -> GetOCRAccuracyAnalyticsUseCase:
    return GetOCRAccuracyAnalyticsUseCase(
        GetOCRAccuracyStatsUseCase(OCRUnitOfWork(container.db_session_factory))
    )


def get_embedding_statistics_analytics_use_case(
    delegate: Annotated[CollectionStatsUseCase, Depends(get_collection_stats_use_case)],
) -> GetEmbeddingStatisticsAnalyticsUseCase:
    return GetEmbeddingStatisticsAnalyticsUseCase(delegate)


def get_retrieval_metrics_analytics_use_case(
    delegate: Annotated[SearchStatisticsUseCase, Depends(get_search_statistics_use_case)],
) -> GetRetrievalMetricsAnalyticsUseCase:
    return GetRetrievalMetricsAnalyticsUseCase(delegate)


def get_prompt_metrics_analytics_use_case(
    uow: AIPlatformUowDep,
) -> GetPromptMetricsAnalyticsUseCase:
    return GetPromptMetricsAnalyticsUseCase(GetPromptMetricsUseCase(uow))


def get_memory_metrics_analytics_use_case(
    container: ContainerDep,
) -> GetMemoryMetricsAnalyticsUseCase:
    return GetMemoryMetricsAnalyticsUseCase(
        GetMemoryMetricsUseCase(MemoryUnitOfWork(container.db_session_factory))
    )
