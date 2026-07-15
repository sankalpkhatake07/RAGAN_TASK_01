"""Analytics API — Question Statistics, LLM Usage, OCR Accuracy,
Embedding Statistics, Retrieval Metrics, Prompt Metrics, Memory Metrics,
Response Quality, Latency, Cost Dashboard (`API_SPEC.md` §12,
Milestone 12). All 10 endpoints are gated by `AI_PLATFORM_MANAGE` (the
same broad admin-visibility permission `platform_admin` already holds —
no single existing permission maps cleanly onto "cross-cutting platform
analytics," so the closest already-established elevated-admin
permission is reused rather than inventing a near-duplicate one).
"""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.schemas.envelope import ResponseEnvelope, ResponseMeta
from app.domain.value_objects import CorrelationId
from app.modules.analytics.api.dependencies import (
    get_cost_dashboard_analytics_use_case,
    get_embedding_statistics_analytics_use_case,
    get_latency_analytics_use_case,
    get_llm_usage_analytics_use_case,
    get_memory_metrics_analytics_use_case,
    get_ocr_accuracy_analytics_use_case,
    get_prompt_metrics_analytics_use_case,
    get_question_statistics_analytics_use_case,
    get_response_quality_analytics_use_case,
    get_retrieval_metrics_analytics_use_case,
)
from app.modules.analytics.api.schemas import (
    CostDashboardSchema,
    EmbeddingStatisticsSchema,
    LatencySchema,
    LLMUsageSchema,
    MemoryMetricsSchema,
    OCRAccuracySchema,
    PromptMetricsSchema,
    QuestionStatisticsSchema,
    ResponseQualitySchema,
    RetrievalMetricsSchema,
)
from app.modules.analytics.application.dtos import AnalyticsRequest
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
from app.modules.identity.api.dependencies import require_permission
from app.modules.identity.domain.ports.security import AccessTokenClaims
from app.modules.identity.domain.services.permissions import Permission

router = APIRouter(prefix="/analytics", tags=["analytics"])

_ManagerPrincipalDep = Annotated[
    AccessTokenClaims, Depends(require_permission(Permission.AI_PLATFORM_MANAGE))
]


def _meta() -> ResponseMeta:
    correlation_id = CorrelationId.new()
    return ResponseMeta(correlation_id=str(correlation_id), request_id=str(correlation_id))


@router.get("/questions", response_model=ResponseEnvelope[QuestionStatisticsSchema])
async def question_statistics(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[
        GetQuestionStatisticsAnalyticsUseCase, Depends(get_question_statistics_analytics_use_case)
    ],
    since_hours: int = 24,
) -> ResponseEnvelope[QuestionStatisticsSchema]:
    result = await use_case.execute(AnalyticsRequest(since_hours=since_hours))
    return ResponseEnvelope(
        data=QuestionStatisticsSchema(total_questions=result.total_questions), meta=_meta()
    )


@router.get("/llm-usage", response_model=ResponseEnvelope[LLMUsageSchema])
async def llm_usage(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[GetLLMUsageAnalyticsUseCase, Depends(get_llm_usage_analytics_use_case)],
    since_hours: int = 24,
) -> ResponseEnvelope[LLMUsageSchema]:
    result = await use_case.execute(AnalyticsRequest(since_hours=since_hours))
    return ResponseEnvelope(data=LLMUsageSchema(**asdict(result)), meta=_meta())


@router.get("/cost", response_model=ResponseEnvelope[CostDashboardSchema])
async def cost_dashboard(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[
        GetCostDashboardAnalyticsUseCase, Depends(get_cost_dashboard_analytics_use_case)
    ],
    since_hours: int = 24,
) -> ResponseEnvelope[CostDashboardSchema]:
    result = await use_case.execute(AnalyticsRequest(since_hours=since_hours))
    return ResponseEnvelope(data=CostDashboardSchema(**asdict(result)), meta=_meta())


@router.get("/latency", response_model=ResponseEnvelope[LatencySchema])
async def latency(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[GetLatencyAnalyticsUseCase, Depends(get_latency_analytics_use_case)],
    since_hours: int = 24,
) -> ResponseEnvelope[LatencySchema]:
    result = await use_case.execute(AnalyticsRequest(since_hours=since_hours))
    return ResponseEnvelope(data=LatencySchema(**asdict(result)), meta=_meta())


@router.get("/ocr-accuracy", response_model=ResponseEnvelope[OCRAccuracySchema])
async def ocr_accuracy(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[
        GetOCRAccuracyAnalyticsUseCase, Depends(get_ocr_accuracy_analytics_use_case)
    ],
    since_hours: int = 24,
) -> ResponseEnvelope[OCRAccuracySchema]:
    result = await use_case.execute(AnalyticsRequest(since_hours=since_hours))
    return ResponseEnvelope(data=OCRAccuracySchema(**asdict(result)), meta=_meta())


@router.get("/embeddings", response_model=ResponseEnvelope[EmbeddingStatisticsSchema])
async def embedding_statistics(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[
        GetEmbeddingStatisticsAnalyticsUseCase,
        Depends(get_embedding_statistics_analytics_use_case),
    ],
) -> ResponseEnvelope[EmbeddingStatisticsSchema]:
    result = await use_case.execute(AnalyticsRequest())
    return ResponseEnvelope(data=EmbeddingStatisticsSchema(**asdict(result)), meta=_meta())


@router.get("/retrieval", response_model=ResponseEnvelope[RetrievalMetricsSchema])
async def retrieval_metrics(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[
        GetRetrievalMetricsAnalyticsUseCase, Depends(get_retrieval_metrics_analytics_use_case)
    ],
    since_hours: int = 24,
) -> ResponseEnvelope[RetrievalMetricsSchema]:
    result = await use_case.execute(AnalyticsRequest(since_hours=since_hours))
    return ResponseEnvelope(data=RetrievalMetricsSchema(**asdict(result)), meta=_meta())


@router.get("/prompts", response_model=ResponseEnvelope[PromptMetricsSchema])
async def prompt_metrics(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[
        GetPromptMetricsAnalyticsUseCase, Depends(get_prompt_metrics_analytics_use_case)
    ],
) -> ResponseEnvelope[PromptMetricsSchema]:
    result = await use_case.execute(AnalyticsRequest())
    return ResponseEnvelope(
        data=PromptMetricsSchema(counts_by_status=result.counts_by_status), meta=_meta()
    )


@router.get("/memory", response_model=ResponseEnvelope[MemoryMetricsSchema])
async def memory_metrics(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[
        GetMemoryMetricsAnalyticsUseCase, Depends(get_memory_metrics_analytics_use_case)
    ],
    since_hours: int = 24,
) -> ResponseEnvelope[MemoryMetricsSchema]:
    result = await use_case.execute(AnalyticsRequest(since_hours=since_hours))
    return ResponseEnvelope(
        data=MemoryMetricsSchema(counts_by_type=result.counts_by_type), meta=_meta()
    )


@router.get("/response-quality", response_model=ResponseEnvelope[ResponseQualitySchema])
async def response_quality(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[
        GetResponseQualityAnalyticsUseCase, Depends(get_response_quality_analytics_use_case)
    ],
    since_hours: int = 24,
) -> ResponseEnvelope[ResponseQualitySchema]:
    result = await use_case.execute(AnalyticsRequest(since_hours=since_hours))
    return ResponseEnvelope(data=ResponseQualitySchema(**asdict(result)), meta=_meta())
