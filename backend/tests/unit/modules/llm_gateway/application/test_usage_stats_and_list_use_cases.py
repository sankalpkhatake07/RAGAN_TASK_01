"""Unit tests for `GetUsageStatsUseCase`/`ListRequestLogsUseCase`."""

from decimal import Decimal
from uuid import uuid4

from app.modules.llm_gateway.application.dtos import ListRequestLogsRequest, UsageStatsRequest
from app.modules.llm_gateway.application.use_cases.get_usage_stats_use_case import (
    GetUsageStatsUseCase,
)
from app.modules.llm_gateway.application.use_cases.list_request_logs_use_case import (
    ListRequestLogsUseCase,
)
from app.modules.llm_gateway.domain.entities import LLMRequestLog
from app.modules.llm_gateway.domain.enums import RequestStatus

from .fakes import FakeLLMGatewayUnitOfWork


def _log(*, tenant_id=None, cache_hit=False, status=RequestStatus.SUCCESS) -> LLMRequestLog:
    return LLMRequestLog(
        tenant_id=tenant_id,
        provider="openai",
        model="gpt-4o",
        prompt_tokens=10,
        completion_tokens=5,
        total_tokens=15,
        cost_usd=Decimal("0.001"),
        latency_ms=200,
        status=status,
        cache_hit=cache_hit,
    )


async def test_usage_stats_computes_cache_hit_rate() -> None:
    uow = FakeLLMGatewayUnitOfWork()
    tenant_id = uuid4()
    await uow.request_logs.add(_log(tenant_id=tenant_id, cache_hit=True))
    await uow.request_logs.add(_log(tenant_id=tenant_id, cache_hit=False))

    use_case = GetUsageStatsUseCase(uow)
    result = await use_case.execute(UsageStatsRequest(tenant_id=tenant_id))

    assert result.total_requests == 2
    assert result.cache_hit_count == 1
    assert result.cache_hit_rate == 0.5


async def test_usage_stats_with_zero_requests_has_zero_cache_rate() -> None:
    uow = FakeLLMGatewayUnitOfWork()
    use_case = GetUsageStatsUseCase(uow)
    result = await use_case.execute(UsageStatsRequest(tenant_id=uuid4()))
    assert result.total_requests == 0
    assert result.cache_hit_rate == 0.0


async def test_list_request_logs_scopes_to_tenant() -> None:
    uow = FakeLLMGatewayUnitOfWork()
    tenant_a, tenant_b = uuid4(), uuid4()
    await uow.request_logs.add(_log(tenant_id=tenant_a))
    await uow.request_logs.add(_log(tenant_id=tenant_b))

    use_case = ListRequestLogsUseCase(uow)
    results = await use_case.execute(ListRequestLogsRequest(tenant_id=tenant_a))

    assert len(results) == 1
    assert results[0].provider == "openai"
