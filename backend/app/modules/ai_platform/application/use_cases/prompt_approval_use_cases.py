"""Approval Workflow + Rollback use cases (Milestone 10 design
explanation — Security §RBAC/Approval Workflow, Implement §Prompt
Rollback). Each writes both the platform-wide `audit_logs` row every
mutating action gets, and a structured `PromptAuditEntry` row (Version
History / rollback UI's data source) in the same transaction.
"""

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.ai_platform.application.dtos import (
    ApprovePromptVersionRequest,
    PromptVersionSummary,
    RejectPromptVersionRequest,
    RollbackPromptVersionRequest,
)
from app.modules.ai_platform.application.use_cases.prompt_use_cases import _version_summary
from app.modules.ai_platform.domain.entities import PromptAuditEntry
from app.modules.ai_platform.domain.enums import AuditAction, RolloutStatus
from app.modules.ai_platform.domain.exceptions import PromptVersionNotFoundError
from app.modules.ai_platform.infrastructure.prompt_diff import unified_diff
from app.modules.ai_platform.infrastructure.unit_of_work import AIPlatformUnitOfWork


class ApprovePromptVersionUseCase(UseCase[ApprovePromptVersionRequest, PromptVersionSummary]):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: ApprovePromptVersionRequest) -> PromptVersionSummary:
        async with self._uow:
            version = await self._uow.prompt_versions.get_by_id(request.version_id)
            if version is None or version.template_id != request.template_id:
                raise PromptVersionNotFoundError(f"Prompt version {request.version_id} not found")

            version.approve(request.actor_id)  # may raise PromptVersionAlreadyDecidedError
            await self._uow.prompt_versions.save(version)

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    actor_id=request.actor_id,
                    action=AuditAction.PROMPT_VERSION_APPROVED.value,
                    target_type="prompt_version",
                    target_id=version.id,
                )
            )
            await self._uow.prompt_audit_entries.add(
                PromptAuditEntry(
                    template_id=request.template_id,
                    version_id=version.id,
                    action=AuditAction.PROMPT_VERSION_APPROVED.value,
                    actor_id=request.actor_id,
                    new_status=version.approval_status.value,
                )
            )
            await self._uow.commit()
            return _version_summary(version)


class RejectPromptVersionUseCase(UseCase[RejectPromptVersionRequest, PromptVersionSummary]):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: RejectPromptVersionRequest) -> PromptVersionSummary:
        async with self._uow:
            version = await self._uow.prompt_versions.get_by_id(request.version_id)
            if version is None or version.template_id != request.template_id:
                raise PromptVersionNotFoundError(f"Prompt version {request.version_id} not found")

            version.reject(request.actor_id)  # may raise PromptVersionAlreadyDecidedError
            await self._uow.prompt_versions.save(version)

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    actor_id=request.actor_id,
                    action=AuditAction.PROMPT_VERSION_REJECTED.value,
                    target_type="prompt_version",
                    target_id=version.id,
                )
            )
            await self._uow.prompt_audit_entries.add(
                PromptAuditEntry(
                    template_id=request.template_id,
                    version_id=version.id,
                    action=AuditAction.PROMPT_VERSION_REJECTED.value,
                    actor_id=request.actor_id,
                    new_status=version.approval_status.value,
                )
            )
            await self._uow.commit()
            return _version_summary(version)


class RollbackPromptVersionUseCase(UseCase[RollbackPromptVersionRequest, PromptVersionSummary]):
    """Rolls the template back to `request.version_id` (must currently
    be `DEPRECATED`): deprecates whatever is currently `active` first,
    then reactivates the target — preserving the "at most one active
    version per template" invariant within one transaction."""

    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: RollbackPromptVersionRequest) -> PromptVersionSummary:
        async with self._uow:
            target = await self._uow.prompt_versions.get_by_id(request.version_id)
            if target is None or target.template_id != request.template_id:
                raise PromptVersionNotFoundError(f"Prompt version {request.version_id} not found")

            currently_active = await self._uow.prompt_versions.get_active_for_template(
                request.template_id
            )
            if currently_active is not None and currently_active.id != target.id:
                currently_active.promote(RolloutStatus.DEPRECATED)
                await self._uow.prompt_versions.save(currently_active)

            target.rollback_activate()  # may raise PromptVersionNotRollbackableError
            await self._uow.prompt_versions.save(target)

            diff_text = (
                unified_diff(
                    currently_active.version_label,
                    currently_active.body,
                    target.version_label,
                    target.body,
                )
                if currently_active is not None
                else ""
            )

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    actor_id=request.actor_id,
                    action=AuditAction.PROMPT_VERSION_ROLLED_BACK.value,
                    target_type="prompt_version",
                    target_id=target.id,
                )
            )
            await self._uow.prompt_audit_entries.add(
                PromptAuditEntry(
                    template_id=request.template_id,
                    version_id=target.id,
                    action=AuditAction.PROMPT_VERSION_ROLLED_BACK.value,
                    actor_id=request.actor_id,
                    previous_status=currently_active.status.value if currently_active else None,
                    new_status=target.status.value,
                    diff=diff_text,
                )
            )
            await self._uow.commit()
            return _version_summary(target)
