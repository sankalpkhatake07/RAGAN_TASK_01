"""Prompt Preview + Prompt Diff + Version History use cases (design
explanation). None of these call a provider — `Do NOT: Generate AI
Answers, Call Providers` is honored by construction: no HTTP
client/provider SDK import exists anywhere in this module."""

from app.application.use_case import UseCase
from app.modules.ai_platform.application.dtos import (
    DiffPromptVersionsRequest,
    DiffPromptVersionsResponse,
    GetPromptHistoryRequest,
    PreviewPromptVersionRequest,
    PreviewPromptVersionResponse,
    PromptAuditEntrySummary,
)
from app.modules.ai_platform.domain.entities import PromptAuditEntry
from app.modules.ai_platform.domain.exceptions import PromptVersionNotFoundError
from app.modules.ai_platform.infrastructure.prompt_diff import unified_diff
from app.modules.ai_platform.infrastructure.rendering.template_renderer import render
from app.modules.ai_platform.infrastructure.unit_of_work import AIPlatformUnitOfWork


class PreviewPromptVersionUseCase(
    UseCase[PreviewPromptVersionRequest, PreviewPromptVersionResponse]
):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: PreviewPromptVersionRequest) -> PreviewPromptVersionResponse:
        async with self._uow:
            version = await self._uow.prompt_versions.get_by_id(request.version_id)
            if version is None or version.template_id != request.template_id:
                raise PromptVersionNotFoundError(f"Prompt version {request.version_id} not found")

        rendered = render(version.body, version.variables, request.variables)
        return PreviewPromptVersionResponse(
            text=rendered.text,
            missing_required=rendered.missing_required,
            warnings=rendered.warnings,
            estimated_tokens=rendered.estimated_tokens,
        )


class DiffPromptVersionsUseCase(UseCase[DiffPromptVersionsRequest, DiffPromptVersionsResponse]):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: DiffPromptVersionsRequest) -> DiffPromptVersionsResponse:
        async with self._uow:
            version = await self._uow.prompt_versions.get_by_id(request.version_id)
            if version is None or version.template_id != request.template_id:
                raise PromptVersionNotFoundError(f"Prompt version {request.version_id} not found")

            against = await self._uow.prompt_versions.get_by_id(request.against_version_id)
            if against is None or against.template_id != request.template_id:
                raise PromptVersionNotFoundError(
                    f"Prompt version {request.against_version_id} not found"
                )

        diff_text = unified_diff(
            against.version_label, against.body, version.version_label, version.body
        )
        return DiffPromptVersionsResponse(
            from_label=against.version_label, to_label=version.version_label, diff=diff_text
        )


def _audit_summary(entry: PromptAuditEntry) -> PromptAuditEntrySummary:
    return PromptAuditEntrySummary(
        id=entry.id,
        template_id=entry.template_id,
        version_id=entry.version_id,
        action=entry.action,
        actor_id=entry.actor_id,
        previous_status=entry.previous_status,
        new_status=entry.new_status,
        diff=entry.diff,
        created_at=entry.created_at,
    )


class GetPromptHistoryUseCase(UseCase[GetPromptHistoryRequest, list[PromptAuditEntrySummary]]):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: GetPromptHistoryRequest) -> list[PromptAuditEntrySummary]:
        async with self._uow:
            entries = await self._uow.prompt_audit_entries.list_for_template(request.template_id)
            return [_audit_summary(entry) for entry in entries]
