"""Repository-level integration tests against a real Postgres (every
migration applied) — CODING_STANDARDS.md §8.
"""

from datetime import timedelta
from uuid import uuid4

from app.core.config import get_settings
from app.infrastructure.db.session import create_engine, create_session_factory
from app.modules.retrieval.domain.entities import RetrievalLog, SearchQuery
from app.modules.retrieval.infrastructure.unit_of_work import RetrievalUnitOfWork
from app.shared.utils.datetime_utils import utc_now


async def test_search_query_round_trips_through_postgres(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    actor_id = uuid4()
    query = SearchQuery(
        actor_id=actor_id, query_text="what is gravity", filters={"subject": "Physics"}, top_k=5
    )
    async with RetrievalUnitOfWork(session_factory) as uow:
        await uow.search_queries.add(query)
        await uow.commit()

    async with RetrievalUnitOfWork(session_factory) as uow:
        fetched = await uow.search_queries.get_by_id_for_tenant(query.id, tenant_id=None)
        assert fetched is not None
        assert fetched.query_text == "what is gravity"
        assert fetched.filters == {"subject": "Physics"}

    await engine.dispose()


async def test_retrieval_log_round_trips_and_stats(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    actor_id = uuid4()
    async with RetrievalUnitOfWork(session_factory) as uow:
        query = await uow.search_queries.add(
            SearchQuery(actor_id=actor_id, query_text="q", filters={}, top_k=10)
        )
        await uow.retrieval_logs.add(
            RetrievalLog(
                search_query_id=query.id,
                embedding_version_id=uuid4(),
                dense_result_count=5,
                sparse_result_count=3,
                fused_result_count=6,
                final_result_count=4,
                confidence_score=0.75,
                cache_hit=False,
                latency_ms=123,
                result_chunk_ids=[uuid4(), uuid4()],
            )
        )
        await uow.commit()

    async with RetrievalUnitOfWork(session_factory) as uow:
        log = await uow.retrieval_logs.get_by_search_query_id(query.id)
        assert log is not None
        assert log.dense_result_count == 5
        assert len(log.result_chunk_ids) == 2

        stats = await uow.retrieval_logs.stats_since(utc_now() - timedelta(hours=1), tenant_id=None)
        assert stats.total_searches >= 1
        assert stats.average_confidence_score > 0.0

    await engine.dispose()
