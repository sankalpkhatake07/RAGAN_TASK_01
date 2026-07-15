"""Lists a tenant's recent `LLMRequestLog` rows — a debug/cost-audit
history endpoint, mirroring `retrieval.SearchStatisticsUseCase`'s
tenant-scoped read pattern."""

from app.application.use_case import UseCase
from app.modules.llm_gateway.application.dtos import ListRequestLogsRequest, RequestLogSummary
from app.modules.llm_gateway.infrastructure.unit_of_work import LLMGatewayUnitOfWork


class ListRequestLogsUseCase(UseCase[ListRequestLogsRequest, list[RequestLogSummary]]):
    def __init__(self, uow: LLMGatewayUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: ListRequestLogsRequest) -> list[RequestLogSummary]:
        async with self._uow:
            logs = await self._uow.request_logs.list_for_tenant(
                tenant_id=request.tenant_id, limit=request.limit, cursor=request.cursor
            )
            return [
                RequestLogSummary(
                    id=log.id,
                    provider=log.provider,
                    model=log.model,
                    status=log.status.value,
                    total_tokens=log.total_tokens,
                    cost_usd=log.cost_usd,
                    latency_ms=log.latency_ms,
                    cache_hit=log.cache_hit,
                    fallback_count=log.fallback_count,
                    created_at=log.created_at,
                )
                for log in logs
            ]
