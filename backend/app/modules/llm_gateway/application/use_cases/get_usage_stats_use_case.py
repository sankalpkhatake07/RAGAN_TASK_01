"""Cost/token/latency rollup — mirrors
`retrieval.SearchStatisticsUseCase`'s exact shape."""

from datetime import timedelta

from app.application.use_case import UseCase
from app.modules.llm_gateway.application.dtos import UsageStatsRequest, UsageStatsResponse
from app.modules.llm_gateway.infrastructure.unit_of_work import LLMGatewayUnitOfWork
from app.shared.utils.datetime_utils import utc_now


class GetUsageStatsUseCase(UseCase[UsageStatsRequest, UsageStatsResponse]):
    def __init__(self, uow: LLMGatewayUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: UsageStatsRequest) -> UsageStatsResponse:
        since = utc_now() - timedelta(hours=request.since_hours)
        async with self._uow:
            stats = await self._uow.request_logs.stats_since(since, tenant_id=request.tenant_id)

        cache_hit_rate = (
            stats.cache_hit_count / stats.total_requests if stats.total_requests else 0.0
        )
        return UsageStatsResponse(
            total_requests=stats.total_requests,
            cache_hit_count=stats.cache_hit_count,
            cache_hit_rate=cache_hit_rate,
            fallback_count=stats.fallback_count,
            error_count=stats.error_count,
            total_tokens=stats.total_tokens,
            total_cost_usd=stats.total_cost_usd,
            average_latency_ms=stats.average_latency_ms,
        )
