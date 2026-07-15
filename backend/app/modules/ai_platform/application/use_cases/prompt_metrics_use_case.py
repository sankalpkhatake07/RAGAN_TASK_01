"""Published for `app.modules.analytics` (Milestone 12) — Prompt Metrics."""

from app.application.use_case import UseCase
from app.modules.ai_platform.infrastructure.unit_of_work import AIPlatformUnitOfWork


class GetPromptMetricsUseCase(UseCase[None, dict[str, int]]):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: None = None) -> dict[str, int]:
        async with self._uow:
            return await self._uow.prompt_versions.count_by_status()
