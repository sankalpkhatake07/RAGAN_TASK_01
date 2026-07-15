"""Unit tests for `DebugRetrievalUseCase` and `SearchStatisticsUseCase`."""

from uuid import uuid4

import pytest

from app.modules.retrieval.application.dtos import DebugRetrievalRequest, SearchStatisticsRequest
from app.modules.retrieval.application.use_cases.debug_retrieval_use_case import (
    DebugRetrievalUseCase,
)
from app.modules.retrieval.application.use_cases.search_statistics_use_case import (
    SearchStatisticsUseCase,
)
from app.modules.retrieval.domain.entities import RetrievalLog, SearchQuery
from app.modules.retrieval.domain.exceptions import SearchQueryNotFoundError
from app.modules.retrieval.domain.ports.repositories import RetrievalStats
from tests.unit.modules.retrieval.application.fakes import FakeRetrievalUnitOfWork


async def test_debug_retrieval_returns_full_pipeline_detail_for_the_owner() -> None:
    uow = FakeRetrievalUnitOfWork()
    owner = uuid4()
    search_query = SearchQuery(actor_id=owner, query_text="q", filters={}, top_k=10)
    await uow.search_queries.add(search_query)
    await uow.retrieval_logs.add(
        RetrievalLog(
            search_query_id=search_query.id,
            dense_result_count=3,
            sparse_result_count=2,
            fused_result_count=4,
            final_result_count=2,
            confidence_score=0.8,
            cache_hit=False,
            latency_ms=42,
            result_chunk_ids=[],
        )
    )

    use_case = DebugRetrievalUseCase(uow)
    result = await use_case.execute(
        DebugRetrievalRequest(
            search_query_id=search_query.id, actor_id=owner, tenant_id=None, can_view_any=False
        )
    )

    assert result.dense_result_count == 3
    assert result.confidence_score == 0.8


async def test_debug_retrieval_rejects_a_different_owner_without_view_any() -> None:
    uow = FakeRetrievalUnitOfWork()
    search_query = SearchQuery(actor_id=uuid4(), query_text="q", filters={}, top_k=10)
    await uow.search_queries.add(search_query)
    await uow.retrieval_logs.add(
        RetrievalLog(
            search_query_id=search_query.id,
            dense_result_count=0,
            sparse_result_count=0,
            fused_result_count=0,
            final_result_count=0,
            confidence_score=0.0,
            cache_hit=False,
            latency_ms=1,
            result_chunk_ids=[],
        )
    )

    use_case = DebugRetrievalUseCase(uow)
    with pytest.raises(SearchQueryNotFoundError):
        await use_case.execute(
            DebugRetrievalRequest(
                search_query_id=search_query.id,
                actor_id=uuid4(),
                tenant_id=None,
                can_view_any=False,
            )
        )


async def test_search_statistics_computes_cache_hit_rate() -> None:
    uow = FakeRetrievalUnitOfWork()
    uow.retrieval_logs.stats = RetrievalStats(
        total_searches=10,
        cache_hit_count=4,
        average_latency_ms=120.0,
        average_confidence_score=0.6,
    )

    use_case = SearchStatisticsUseCase(uow)
    result = await use_case.execute(SearchStatisticsRequest(tenant_id=None))

    assert result.cache_hit_rate == 0.4


async def test_search_statistics_handles_zero_searches() -> None:
    uow = FakeRetrievalUnitOfWork()
    use_case = SearchStatisticsUseCase(uow)

    result = await use_case.execute(SearchStatisticsRequest(tenant_id=None))

    assert result.cache_hit_rate == 0.0
