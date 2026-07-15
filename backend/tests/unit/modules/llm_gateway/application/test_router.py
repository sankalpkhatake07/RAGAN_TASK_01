"""Unit tests for `ProviderRouter` — every routing strategy, against a
fake `ListActiveModelVersionsForCapabilityUseCase`."""

from decimal import Decimal
from uuid import uuid4

import pytest

from app.modules.ai_platform.application.dtos import ResolvedModel
from app.modules.llm_gateway.application.router import ProviderRouter
from app.modules.llm_gateway.domain.enums import RoutingStrategy
from app.modules.llm_gateway.domain.exceptions import NoRoutingCandidateError
from app.modules.llm_gateway.infrastructure.health_tracker import ProviderHealthTracker


def _resolved(provider: str, cost: str, *, model_version_id=None) -> ResolvedModel:
    return ResolvedModel(
        model_id=uuid4(),
        model_version_id=model_version_id or uuid4(),
        name=f"{provider}-model",
        provider=provider,
        version_label="v1",
        cost_per_1k_tokens=Decimal(cost),
    )


class _FakeListActiveModels:
    def __init__(self, candidates: list[ResolvedModel]) -> None:
        self._candidates = candidates

    async def execute(self, request) -> list[ResolvedModel]:  # noqa: ARG002
        return self._candidates


async def test_cost_strategy_sorts_cheapest_first() -> None:
    candidates = [_resolved("openai", "0.02"), _resolved("anthropic", "0.01")]
    router = ProviderRouter(
        _FakeListActiveModels(candidates), ProviderHealthTracker(), priority_order=[]
    )
    ranked = await router.rank_candidates(
        capability_tag="generation", strategy=RoutingStrategy.COST
    )
    assert [c.provider for c in ranked] == ["anthropic", "openai"]


async def test_latency_strategy_sorts_fastest_first() -> None:
    candidates = [_resolved("openai", "0.01"), _resolved("anthropic", "0.01")]
    tracker = ProviderHealthTracker()
    tracker.record_latency("openai", 500.0)
    tracker.record_latency("anthropic", 100.0)
    router = ProviderRouter(_FakeListActiveModels(candidates), tracker, priority_order=[])
    ranked = await router.rank_candidates(
        capability_tag="generation", strategy=RoutingStrategy.LATENCY
    )
    assert [c.provider for c in ranked] == ["anthropic", "openai"]


async def test_priority_strategy_uses_configured_order() -> None:
    candidates = [_resolved("openai", "0.01"), _resolved("anthropic", "0.01")]
    router = ProviderRouter(
        _FakeListActiveModels(candidates),
        ProviderHealthTracker(),
        priority_order=["anthropic", "openai"],
    )
    ranked = await router.rank_candidates(
        capability_tag="generation", strategy=RoutingStrategy.PRIORITY
    )
    assert [c.provider for c in ranked] == ["anthropic", "openai"]


async def test_manual_strategy_selects_exact_version() -> None:
    target_id = uuid4()
    candidates = [
        _resolved("openai", "0.01"),
        _resolved("anthropic", "0.01", model_version_id=target_id),
    ]
    router = ProviderRouter(
        _FakeListActiveModels(candidates), ProviderHealthTracker(), priority_order=[]
    )
    ranked = await router.rank_candidates(
        capability_tag="generation",
        strategy=RoutingStrategy.MANUAL,
        manual_model_version_id=target_id,
    )
    assert len(ranked) == 1
    assert ranked[0].model_version_id == target_id


async def test_manual_strategy_raises_when_version_not_a_candidate() -> None:
    candidates = [_resolved("openai", "0.01")]
    router = ProviderRouter(
        _FakeListActiveModels(candidates), ProviderHealthTracker(), priority_order=[]
    )
    with pytest.raises(NoRoutingCandidateError):
        await router.rank_candidates(
            capability_tag="generation",
            strategy=RoutingStrategy.MANUAL,
            manual_model_version_id=uuid4(),
        )


async def test_raises_when_no_candidates_at_all() -> None:
    router = ProviderRouter(_FakeListActiveModels([]), ProviderHealthTracker(), priority_order=[])
    with pytest.raises(NoRoutingCandidateError):
        await router.rank_candidates(capability_tag="generation", strategy=RoutingStrategy.COST)
