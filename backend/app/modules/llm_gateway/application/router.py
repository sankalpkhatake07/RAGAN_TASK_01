"""Provider Router (design explanation §2) — ranks the active
`ResolvedModel` candidates a capability tag resolves to, using one of
five strategies. Depends only on `ai_platform`'s published
`ListActiveModelVersionsForCapabilityUseCase` — never that module's
repositories/ORM directly, the same cross-module discipline every
prior module extension already followed.
"""

from uuid import UUID

from app.modules.ai_platform.application.dtos import ResolveActiveModelRequest, ResolvedModel
from app.modules.ai_platform.application.use_cases.list_active_models_use_case import (
    ListActiveModelVersionsForCapabilityUseCase,
)
from app.modules.llm_gateway.domain.enums import RoutingStrategy
from app.modules.llm_gateway.domain.exceptions import NoRoutingCandidateError
from app.modules.llm_gateway.infrastructure.health_tracker import ProviderHealthTracker


class ProviderRouter:
    def __init__(
        self,
        list_active_models: ListActiveModelVersionsForCapabilityUseCase,
        health_tracker: ProviderHealthTracker,
        *,
        priority_order: list[str],
    ) -> None:
        self._list_active_models = list_active_models
        self._health_tracker = health_tracker
        self._priority_order = priority_order

    async def rank_candidates(
        self,
        *,
        capability_tag: str,
        strategy: RoutingStrategy,
        manual_model_version_id: UUID | None = None,
    ) -> list[ResolvedModel]:
        candidates = await self._list_active_models.execute(
            ResolveActiveModelRequest(capability_tag=capability_tag)
        )
        if not candidates:
            raise NoRoutingCandidateError(
                f"No active model version found for capability {capability_tag!r}"
            )

        if strategy == RoutingStrategy.MANUAL:
            matched = [c for c in candidates if c.model_version_id == manual_model_version_id]
            if not matched:
                raise NoRoutingCandidateError(
                    f"Model version {manual_model_version_id} is not an active candidate "
                    f"for capability {capability_tag!r}"
                )
            return matched

        if strategy == RoutingStrategy.COST:
            return sorted(candidates, key=lambda c: c.cost_per_1k_tokens)

        if strategy == RoutingStrategy.LATENCY:
            return sorted(candidates, key=lambda c: self._health_tracker.p50_latency_ms(c.provider))

        # PRIORITY and CAPABILITY (candidates are already capability-filtered
        # by the repository call itself) both tie-break on the configured
        # provider priority order.
        return sorted(candidates, key=lambda c: self._priority_index(c.provider))

    def _priority_index(self, provider: str) -> int:
        try:
            return self._priority_order.index(provider)
        except ValueError:
            return len(self._priority_order)
