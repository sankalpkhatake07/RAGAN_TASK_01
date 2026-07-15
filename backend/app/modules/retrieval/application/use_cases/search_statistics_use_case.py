"""Search Statistics (design explanation — REST APIs): aggregate
retrieval metrics over a trailing time window."""

from datetime import timedelta

from app.application.use_case import UseCase
from app.modules.retrieval.application.dtos import SearchStatisticsRequest, SearchStatisticsResponse
from app.modules.retrieval.infrastructure.unit_of_work import RetrievalUnitOfWork
from app.shared.utils.datetime_utils import utc_now


class SearchStatisticsUseCase(UseCase[SearchStatisticsRequest, SearchStatisticsResponse]):
    def __init__(self, uow: RetrievalUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: SearchStatisticsRequest) -> SearchStatisticsResponse:
        since = utc_now() - timedelta(hours=request.since_hours)
        async with self._uow:
            stats = await self._uow.retrieval_logs.stats_since(since, tenant_id=request.tenant_id)

        cache_hit_rate = (
            stats.cache_hit_count / stats.total_searches if stats.total_searches else 0.0
        )
        return SearchStatisticsResponse(
            total_searches=stats.total_searches,
            cache_hit_count=stats.cache_hit_count,
            cache_hit_rate=cache_hit_rate,
            average_latency_ms=stats.average_latency_ms,
            average_confidence_score=stats.average_confidence_score,
        )
