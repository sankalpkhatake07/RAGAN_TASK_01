"""Resolves the active `PromptVersion` for a known template key —
published for `app.modules.answer_generation` (Milestone 11) to fetch
the grounding/QA prompt to render, the same "narrow, published,
additive extension through the module's existing seam" pattern
`ResolveActiveModelForCapabilityUseCase` (Milestone 8) and
`ListActiveModelVersionsForCapabilityUseCase` (Milestone 9) already
established for this module.
"""

from dataclasses import dataclass

from app.application.use_case import UseCase
from app.modules.ai_platform.application.dtos import PromptVersionSummary
from app.modules.ai_platform.application.use_cases.prompt_use_cases import _version_summary
from app.modules.ai_platform.domain.exceptions import PromptTemplateNotFoundError
from app.modules.ai_platform.infrastructure.unit_of_work import AIPlatformUnitOfWork


@dataclass(frozen=True, slots=True)
class ResolveActivePromptRequest:
    template_key: str


class ResolveActivePromptForTemplateKeyUseCase(
    UseCase[ResolveActivePromptRequest, PromptVersionSummary | None]
):
    """Returns `None` (not an error) when the template exists but has no
    `active` version yet — a real, expected state during initial
    rollout, distinct from `PromptTemplateNotFoundError` (the key itself
    is unregistered, a configuration error worth raising loudly)."""

    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: ResolveActivePromptRequest) -> PromptVersionSummary | None:
        async with self._uow:
            template = await self._uow.prompt_templates.get_by_key(request.template_key)
            if template is None:
                raise PromptTemplateNotFoundError(
                    f"Prompt template '{request.template_key}' not found"
                )

            version = await self._uow.prompt_versions.get_active_for_template(template.id)
            return _version_summary(version) if version is not None else None
