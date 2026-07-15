"""Analytics use cases — each is a thin wrapper around an already-
published use case from the module that actually owns the underlying
table (`API_SPEC.md` §12, Milestone 12). No cross-module ORM/repository
access — every number here comes from a real, already-tested query,
composed rather than reimplemented (CODING_STANDARDS.md §3).
"""

from app.application.use_case import UseCase
from app.modules.ai_platform.application.use_cases.prompt_metrics_use_case import (
    GetPromptMetricsUseCase,
)
from app.modules.analytics.application.dtos import (
    AnalyticsRequest,
    CostDashboardDto,
    EmbeddingStatisticsDto,
    LatencyDto,
    LLMUsageDto,
    MemoryMetricsDto,
    OCRAccuracyDto,
    PromptMetricsDto,
    QuestionStatisticsDto,
    ResponseQualityDto,
    RetrievalMetricsDto,
)
from app.modules.embedding.application.dtos import CollectionStatsRequest
from app.modules.embedding.application.use_cases.collection_stats_use_case import (
    CollectionStatsUseCase,
)
from app.modules.llm_gateway.application.dtos import UsageStatsRequest
from app.modules.llm_gateway.application.use_cases.get_usage_stats_use_case import (
    GetUsageStatsUseCase,
)
from app.modules.memory.application.use_cases.memory_metrics_use_case import (
    GetMemoryMetricsRequest,
    GetMemoryMetricsUseCase,
)
from app.modules.ocr.application.use_cases.accuracy_stats_use_case import (
    GetOCRAccuracyStatsRequest,
    GetOCRAccuracyStatsUseCase,
)
from app.modules.questions.application.use_cases.statistics_use_cases import (
    GetQuestionStatisticsUseCase,
    GetResponseQualityUseCase,
)
from app.modules.questions.application.use_cases.statistics_use_cases import (
    StatisticsRequest as QuestionsStatisticsRequest,
)
from app.modules.retrieval.application.dtos import SearchStatisticsRequest
from app.modules.retrieval.application.use_cases.search_statistics_use_case import (
    SearchStatisticsUseCase,
)


class GetQuestionStatisticsAnalyticsUseCase(UseCase[AnalyticsRequest, QuestionStatisticsDto]):
    def __init__(self, delegate: GetQuestionStatisticsUseCase) -> None:
        self._delegate = delegate

    async def execute(self, request: AnalyticsRequest) -> QuestionStatisticsDto:
        result = await self._delegate.execute(
            QuestionsStatisticsRequest(since_hours=request.since_hours)
        )
        return QuestionStatisticsDto(total_questions=result.total_questions)


class GetLLMUsageAnalyticsUseCase(UseCase[AnalyticsRequest, LLMUsageDto]):
    def __init__(self, delegate: GetUsageStatsUseCase) -> None:
        self._delegate = delegate

    async def execute(self, request: AnalyticsRequest) -> LLMUsageDto:
        result = await self._delegate.execute(
            UsageStatsRequest(tenant_id=None, since_hours=request.since_hours)
        )
        return LLMUsageDto(
            total_requests=result.total_requests,
            cache_hit_count=result.cache_hit_count,
            cache_hit_rate=result.cache_hit_rate,
            fallback_count=result.fallback_count,
            error_count=result.error_count,
            total_tokens=result.total_tokens,
        )


class GetCostDashboardAnalyticsUseCase(UseCase[AnalyticsRequest, CostDashboardDto]):
    def __init__(self, delegate: GetUsageStatsUseCase) -> None:
        self._delegate = delegate

    async def execute(self, request: AnalyticsRequest) -> CostDashboardDto:
        result = await self._delegate.execute(
            UsageStatsRequest(tenant_id=None, since_hours=request.since_hours)
        )
        return CostDashboardDto(
            total_cost_usd=result.total_cost_usd,
            total_tokens=result.total_tokens,
            total_requests=result.total_requests,
        )


class GetLatencyAnalyticsUseCase(UseCase[AnalyticsRequest, LatencyDto]):
    def __init__(
        self,
        llm_usage_use_case: GetUsageStatsUseCase,
        search_stats_use_case: SearchStatisticsUseCase,
    ) -> None:
        self._llm_usage_use_case = llm_usage_use_case
        self._search_stats_use_case = search_stats_use_case

    async def execute(self, request: AnalyticsRequest) -> LatencyDto:
        llm_stats = await self._llm_usage_use_case.execute(
            UsageStatsRequest(tenant_id=None, since_hours=request.since_hours)
        )
        search_stats = await self._search_stats_use_case.execute(
            SearchStatisticsRequest(tenant_id=None, since_hours=request.since_hours)
        )
        return LatencyDto(
            llm_average_latency_ms=llm_stats.average_latency_ms,
            retrieval_average_latency_ms=search_stats.average_latency_ms,
        )


class GetOCRAccuracyAnalyticsUseCase(UseCase[AnalyticsRequest, OCRAccuracyDto]):
    def __init__(self, delegate: GetOCRAccuracyStatsUseCase) -> None:
        self._delegate = delegate

    async def execute(self, request: AnalyticsRequest) -> OCRAccuracyDto:
        result = await self._delegate.execute(
            GetOCRAccuracyStatsRequest(since_hours=request.since_hours)
        )
        return OCRAccuracyDto(
            total_jobs=result.total_jobs,
            completed_count=result.completed_count,
            degraded_count=result.degraded_count,
            failed_count=result.failed_count,
            average_confidence=result.average_confidence,
        )


class GetEmbeddingStatisticsAnalyticsUseCase(UseCase[AnalyticsRequest, EmbeddingStatisticsDto]):
    def __init__(self, delegate: CollectionStatsUseCase) -> None:
        self._delegate = delegate

    async def execute(self, request: AnalyticsRequest) -> EmbeddingStatisticsDto:
        result = await self._delegate.execute(CollectionStatsRequest())
        return EmbeddingStatisticsDto(
            embedding_version_id=str(result.embedding_version_id),
            collection_name=result.collection_name,
            provider=result.provider,
            points_count=result.points_count,
            vectors_count=result.vectors_count,
        )


class GetRetrievalMetricsAnalyticsUseCase(UseCase[AnalyticsRequest, RetrievalMetricsDto]):
    def __init__(self, delegate: SearchStatisticsUseCase) -> None:
        self._delegate = delegate

    async def execute(self, request: AnalyticsRequest) -> RetrievalMetricsDto:
        result = await self._delegate.execute(
            SearchStatisticsRequest(tenant_id=None, since_hours=request.since_hours)
        )
        return RetrievalMetricsDto(
            total_searches=result.total_searches,
            cache_hit_rate=result.cache_hit_rate,
            average_confidence_score=result.average_confidence_score,
        )


class GetPromptMetricsAnalyticsUseCase(UseCase[AnalyticsRequest, PromptMetricsDto]):
    def __init__(self, delegate: GetPromptMetricsUseCase) -> None:
        self._delegate = delegate

    async def execute(self, request: AnalyticsRequest) -> PromptMetricsDto:
        result = await self._delegate.execute(None)
        return PromptMetricsDto(counts_by_status=result)


class GetMemoryMetricsAnalyticsUseCase(UseCase[AnalyticsRequest, MemoryMetricsDto]):
    def __init__(self, delegate: GetMemoryMetricsUseCase) -> None:
        self._delegate = delegate

    async def execute(self, request: AnalyticsRequest) -> MemoryMetricsDto:
        result = await self._delegate.execute(
            GetMemoryMetricsRequest(since_hours=request.since_hours)
        )
        return MemoryMetricsDto(counts_by_type=result)


class GetResponseQualityAnalyticsUseCase(UseCase[AnalyticsRequest, ResponseQualityDto]):
    def __init__(self, delegate: GetResponseQualityUseCase) -> None:
        self._delegate = delegate

    async def execute(self, request: AnalyticsRequest) -> ResponseQualityDto:
        result = await self._delegate.execute(
            QuestionsStatisticsRequest(since_hours=request.since_hours)
        )
        return ResponseQualityDto(
            up_count=result.up_count,
            down_count=result.down_count,
            neutral_count=result.neutral_count,
            satisfaction_rate=result.satisfaction_rate,
        )
