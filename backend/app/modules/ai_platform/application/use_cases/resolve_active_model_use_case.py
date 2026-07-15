"""Resolves the model version an `llm_router` node (Milestone 8) should
select for a given capability — published for `app.modules.workflow` to
depend on, the same cross-module reuse pattern established since
chunking depended on OCR.

`ModelVersionRepositoryPort.list_active_by_capability` was built in
Milestone 3 as plumbing for "a future consumer (Milestone 7's Multi-LLM
Gateway)" but never actually called anywhere until now. Since
`ModelVersion` deliberately allows multiple simultaneously-`active` rows
per capability (`AI_PLATFORM.md` §0c — routing/failover needs more than
one live candidate), this use case adds the tie-break policy neither the
design doc nor the registry itself prescribes: **cheapest
`cost_per_1k_tokens` wins**, ties broken by earliest `promoted_at`.
"""

from app.application.use_case import UseCase
from app.modules.ai_platform.application.dtos import (
    ResolveActiveModelRequest,
    ResolvedModel,
)
from app.modules.ai_platform.domain.exceptions import (
    ModelNotFoundError,
    NoActiveModelForCapabilityError,
)
from app.modules.ai_platform.infrastructure.unit_of_work import AIPlatformUnitOfWork


class ResolveActiveModelForCapabilityUseCase(UseCase[ResolveActiveModelRequest, ResolvedModel]):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: ResolveActiveModelRequest) -> ResolvedModel:
        async with self._uow:
            candidates = await self._uow.model_versions.list_active_by_capability(
                request.capability_tag
            )
            if not candidates:
                raise NoActiveModelForCapabilityError(
                    f"No active model version found for capability {request.capability_tag!r}"
                )

            chosen = min(
                candidates,
                key=lambda v: (v.cost_per_1k_tokens, v.promoted_at or v.created_at),
            )

            model = await self._uow.models.get_by_id(chosen.model_id)
            if model is None:
                raise ModelNotFoundError(f"Model {chosen.model_id} not found")

            return ResolvedModel(
                model_id=model.id,
                model_version_id=chosen.id,
                name=model.name,
                provider=model.provider,
                version_label=chosen.version_label,
                cost_per_1k_tokens=chosen.cost_per_1k_tokens,
            )
