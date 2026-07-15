"""Prompt Registry use cases (`AI_PLATFORM.md` §2).

Each use case owns exactly one `AIPlatformUnitOfWork` transaction and
writes its audit trail inside it (CODING_STANDARDS.md §19), mirroring the
Identity module's established convention.
"""

from uuid import UUID

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.ai_platform.application.dtos import (
    DeletePromptTemplateRequest,
    PromotePromptVersionRequest,
    PromptTemplateSummary,
    PromptVersionSummary,
    RegisterPromptTemplateRequest,
    RegisterPromptVersionRequest,
    UpdatePromptTemplateRequest,
    VariableSpec,
)
from app.modules.ai_platform.domain.entities import PromptTemplate, PromptVariable, PromptVersion
from app.modules.ai_platform.domain.enums import AuditAction, RolloutStatus
from app.modules.ai_platform.domain.exceptions import (
    DuplicatePromptTemplateError,
    DuplicatePromptVersionError,
    PromptTemplateInUseError,
    PromptTemplateNotFoundError,
    PromptVersionAlreadyActiveError,
    PromptVersionNotFoundError,
)
from app.modules.ai_platform.infrastructure.rendering.template_renderer import (
    validate_syntax,
    validate_variables_declared,
)
from app.modules.ai_platform.infrastructure.unit_of_work import AIPlatformUnitOfWork


def _template_summary(template: PromptTemplate) -> PromptTemplateSummary:
    return PromptTemplateSummary(
        id=template.id,
        key=template.key,
        description=template.description,
        category=template.category,
        target_capability_tags=template.target_capability_tags,
        created_at=template.created_at,
    )


def _version_summary(version: PromptVersion) -> PromptVersionSummary:
    return PromptVersionSummary(
        id=version.id,
        template_id=version.template_id,
        version_label=version.version_label,
        body=version.body,
        variables=tuple(
            VariableSpec(
                name=v.name,
                is_required=v.is_required,
                default_value=v.default_value,
                description=v.description,
            )
            for v in version.variables
        ),
        status=version.status,
        promoted_at=version.promoted_at,
        approval_status=version.approval_status,
        approved_by=version.approved_by,
        approved_at=version.approved_at,
        created_at=version.created_at,
    )


class RegisterPromptTemplateUseCase(UseCase[RegisterPromptTemplateRequest, PromptTemplateSummary]):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: RegisterPromptTemplateRequest) -> PromptTemplateSummary:
        async with self._uow:
            existing = await self._uow.prompt_templates.get_by_key(request.key)
            if existing is not None:
                raise DuplicatePromptTemplateError(
                    f"Prompt template '{request.key}' is already registered"
                )

            template = await self._uow.prompt_templates.add(
                PromptTemplate(
                    key=request.key,
                    description=request.description,
                    category=request.category,
                    target_capability_tags=request.target_capability_tags,
                )
            )

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    actor_id=request.actor_id,
                    action=AuditAction.PROMPT_TEMPLATE_REGISTERED.value,
                    target_type="prompt_template",
                    target_id=template.id,
                    metadata={"key": template.key},
                )
            )
            await self._uow.commit()
            return _template_summary(template)


class UpdatePromptTemplateUseCase(UseCase[UpdatePromptTemplateRequest, PromptTemplateSummary]):
    """Updates a template's own metadata (description/category/target
    capability tags) — never `key`, and never a version's `body` (bodies
    are immutable once registered, a new `PromptVersion` is always the
    way to change prompt content)."""

    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: UpdatePromptTemplateRequest) -> PromptTemplateSummary:
        async with self._uow:
            template = await self._uow.prompt_templates.get_by_id(request.template_id)
            if template is None:
                raise PromptTemplateNotFoundError(
                    f"Prompt template {request.template_id} not found"
                )

            if request.description is not None:
                template.description = request.description
            if request.category is not None:
                template.category = request.category
            if request.target_capability_tags is not None:
                template.target_capability_tags = request.target_capability_tags
            template.touch()

            await self._uow.prompt_templates.save(template)
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    actor_id=request.actor_id,
                    action=AuditAction.PROMPT_TEMPLATE_UPDATED.value,
                    target_type="prompt_template",
                    target_id=template.id,
                )
            )
            await self._uow.commit()
            return _template_summary(template)


class DeletePromptTemplateUseCase(UseCase[DeletePromptTemplateRequest, None]):
    """Only allowed if the template has zero `active` versions — a
    template in production use can't be deleted out from under its
    consumers."""

    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: DeletePromptTemplateRequest) -> None:
        async with self._uow:
            template = await self._uow.prompt_templates.get_by_id(request.template_id)
            if template is None:
                raise PromptTemplateNotFoundError(
                    f"Prompt template {request.template_id} not found"
                )

            active_version = await self._uow.prompt_versions.get_active_for_template(template.id)
            if active_version is not None:
                raise PromptTemplateInUseError(
                    f"Prompt template {template.id} has an active version "
                    f"({active_version.id}) and cannot be deleted"
                )

            await self._uow.prompt_templates.delete(template.id)
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    actor_id=request.actor_id,
                    action=AuditAction.PROMPT_TEMPLATE_DELETED.value,
                    target_type="prompt_template",
                    target_id=template.id,
                )
            )
            await self._uow.commit()


class ListPromptTemplatesUseCase(UseCase[None, list[PromptTemplateSummary]]):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: None = None) -> list[PromptTemplateSummary]:
        async with self._uow:
            templates = await self._uow.prompt_templates.list_all()
            return [_template_summary(template) for template in templates]


class RegisterPromptVersionUseCase(UseCase[RegisterPromptVersionRequest, PromptVersionSummary]):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: RegisterPromptVersionRequest) -> PromptVersionSummary:
        async with self._uow:
            template = await self._uow.prompt_templates.get_by_id(request.template_id)
            if template is None:
                raise PromptTemplateNotFoundError(
                    f"Prompt template {request.template_id} not found"
                )

            existing = await self._uow.prompt_versions.get_by_template_and_label(
                request.template_id, request.version_label
            )
            if existing is not None:
                raise DuplicatePromptVersionError(
                    f"Version '{request.version_label}' already exists for "
                    f"template {template.id}"
                )

            # Template Validation (design explanation): malformed syntax
            # or a referenced-but-undeclared variable is rejected here,
            # before the version is ever persisted.
            validate_syntax(request.body)
            declared_names = {v.name for v in request.variables}
            validate_variables_declared(request.body, declared_names)

            version = PromptVersion(
                template_id=request.template_id,
                version_label=request.version_label,
                body=request.body,
            )
            version.variables = [
                PromptVariable(
                    prompt_version_id=version.id,
                    name=v.name,
                    is_required=v.is_required,
                    default_value=v.default_value,
                    description=v.description,
                )
                for v in request.variables
            ]
            version = await self._uow.prompt_versions.add(version)

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    actor_id=request.actor_id,
                    action=AuditAction.PROMPT_VERSION_REGISTERED.value,
                    target_type="prompt_version",
                    target_id=version.id,
                    metadata={
                        "template_id": str(template.id),
                        "version_label": version.version_label,
                    },
                )
            )
            await self._uow.commit()
            return _version_summary(version)


class ListPromptVersionsUseCase(UseCase[UUID, list[PromptVersionSummary]]):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: UUID) -> list[PromptVersionSummary]:
        async with self._uow:
            template = await self._uow.prompt_templates.get_by_id(request)
            if template is None:
                raise PromptTemplateNotFoundError(f"Prompt template {request} not found")

            versions = await self._uow.prompt_versions.list_for_template(request)
            return [_version_summary(version) for version in versions]


class PromotePromptVersionUseCase(UseCase[PromotePromptVersionRequest, PromptVersionSummary]):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: PromotePromptVersionRequest) -> PromptVersionSummary:
        async with self._uow:
            version = await self._uow.prompt_versions.get_by_id(request.version_id)
            if version is None or version.template_id != request.template_id:
                raise PromptVersionNotFoundError(f"Prompt version {request.version_id} not found")

            if request.target_status == RolloutStatus.ACTIVE:
                currently_active = await self._uow.prompt_versions.get_active_for_template(
                    request.template_id
                )
                if currently_active is not None and currently_active.id != version.id:
                    raise PromptVersionAlreadyActiveError(
                        f"Template {request.template_id} already has an active version "
                        f"({currently_active.id}); deprecate it before promoting a new one"
                    )

            previous_status = version.status
            version.promote(request.target_status)  # may raise PromptVersionNotApprovedError
            await self._uow.prompt_versions.save(version)

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    actor_id=request.actor_id,
                    action=AuditAction.PROMPT_VERSION_PROMOTED.value,
                    target_type="prompt_version",
                    target_id=version.id,
                    metadata={
                        "from_status": previous_status.value,
                        "to_status": version.status.value,
                    },
                )
            )
            await self._uow.commit()
            return _version_summary(version)
