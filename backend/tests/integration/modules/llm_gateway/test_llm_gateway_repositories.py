"""Repository-level integration tests against a real Postgres (every
migration applied) — CODING_STANDARDS.md §8.
"""

from decimal import Decimal
from uuid import uuid4

from app.core.config import get_settings
from app.infrastructure.db.session import create_engine, create_session_factory
from app.modules.llm_gateway.domain.entities import LLMRequestLog
from app.modules.llm_gateway.domain.enums import RequestStatus
from app.modules.llm_gateway.infrastructure.unit_of_work import LLMGatewayUnitOfWork
from app.shared.utils.datetime_utils import utc_now


def _log(**overrides: object) -> LLMRequestLog:
    defaults: dict[str, object] = {
        "provider": "openai",
        "model": "gpt-4o",
        "prompt_tokens": 10,
        "completion_tokens": 5,
        "total_tokens": 15,
        "cost_usd": Decimal("0.001"),
        "latency_ms": 200,
        "status": RequestStatus.SUCCESS,
    }
    defaults.update(overrides)
    return LLMRequestLog(**defaults)  # type: ignore[arg-type]


async def test_llm_request_log_round_trips_through_postgres(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    tenant_id = uuid4()
    log = _log(tenant_id=tenant_id)
    async with LLMGatewayUnitOfWork(session_factory) as uow:
        await uow.request_logs.add(log)
        await uow.commit()

    async with LLMGatewayUnitOfWork(session_factory) as uow:
        fetched = await uow.request_logs.get_by_id(log.id)
        assert fetched is not None
        assert fetched.provider == "openai"
        assert fetched.total_tokens == 15
        assert fetched.cost_usd == Decimal("0.001")

    await engine.dispose()


async def test_list_for_tenant_scopes_and_orders(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    tenant_a, tenant_b = uuid4(), uuid4()
    async with LLMGatewayUnitOfWork(session_factory) as uow:
        first = await uow.request_logs.add(_log(tenant_id=tenant_a))
        await uow.request_logs.add(_log(tenant_id=tenant_b))
        await uow.commit()

    async with LLMGatewayUnitOfWork(session_factory) as uow:
        results = await uow.request_logs.list_for_tenant(tenant_id=tenant_a, limit=10, cursor=None)
        assert [r.id for r in results] == [first.id]

    await engine.dispose()


async def test_stats_since_aggregates_correctly(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    tenant_id = uuid4()
    async with LLMGatewayUnitOfWork(session_factory) as uow:
        await uow.request_logs.add(_log(tenant_id=tenant_id, cache_hit=True))
        await uow.request_logs.add(
            _log(
                tenant_id=tenant_id,
                status=RequestStatus.ERROR,
                total_tokens=0,
                cost_usd=Decimal("0"),
            )
        )
        await uow.commit()

    async with LLMGatewayUnitOfWork(session_factory) as uow:
        stats = await uow.request_logs.stats_since(
            utc_now().replace(year=2000), tenant_id=tenant_id
        )
        assert stats.total_requests == 2
        assert stats.cache_hit_count == 1
        assert stats.error_count == 1

    await engine.dispose()
