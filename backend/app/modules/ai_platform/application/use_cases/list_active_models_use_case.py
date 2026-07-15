"""Lists every active model version for a capability — published for
`app.modules.llm_gateway`'s `ProviderRouter` (Milestone 9) to rank
itself (by cost/latency/priority), unlike `ResolveActiveModelFor
CapabilityUseCase` (Milestone 8), which picks a single winner via its
own fixed cheapest-first tie-break. Same underlying repository read
(`ModelVersionRepositoryPort.list_active_by_capability`), just not
collapsed to one result before returning.
"""

from app.application.use_case import UseCase
from app.modules.ai_platform.application.dtos import (
    ResolveActiveModelRequest,
    ResolvedModel,
)
from app.modules.ai_platform.infrastructure.unit_of_work import AIPlatformUnitOfWork


class ListActiveModelVersionsForCapabilityUseCase(
    UseCase[ResolveActiveModelRequest, list[ResolvedModel]]
):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: ResolveActiveModelRequest) -> list[ResolvedModel]:
        async with self._uow:
            candidates = await self._uow.model_versions.list_active_by_capability(
                request.capability_tag
            )
            resolved: list[ResolvedModel] = []
            for version in candidates:
                model = await self._uow.models.get_by_id(version.model_id)
                if model is None:
                    continue
                resolved.append(
                    ResolvedModel(
                        model_id=model.id,
                        model_version_id=version.id,
                        name=model.name,
                        provider=model.provider,
                        version_label=version.version_label,
                        cost_per_1k_tokens=version.cost_per_1k_tokens,
                    )
                )
            return resolved
