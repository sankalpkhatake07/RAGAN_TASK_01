"""FastAPI `Depends` providers for the AI Platform module.

Every use case is constructed here, per request, from the composition
root's adapters (`app.core.container.Container`) — routers depend on
these functions, never on a concrete adapter or the container itself
(ARCHITECTURE.md §6). Mirrors `app.modules.identity.api.dependencies`'s
established pattern.
"""

from typing import Annotated

from fastapi import Depends

from app.api.dependencies import get_container
from app.core.container import Container
from app.modules.ai_platform.application.use_cases.model_use_cases import (
    ListModelsUseCase,
    ListModelVersionsUseCase,
    PromoteModelVersionUseCase,
    RegisterModelUseCase,
    RegisterModelVersionUseCase,
)
from app.modules.ai_platform.application.use_cases.prompt_approval_use_cases import (
    ApprovePromptVersionUseCase,
    RejectPromptVersionUseCase,
    RollbackPromptVersionUseCase,
)
from app.modules.ai_platform.application.use_cases.prompt_preview_use_cases import (
    DiffPromptVersionsUseCase,
    GetPromptHistoryUseCase,
    PreviewPromptVersionUseCase,
)
from app.modules.ai_platform.application.use_cases.prompt_use_cases import (
    DeletePromptTemplateUseCase,
    ListPromptTemplatesUseCase,
    ListPromptVersionsUseCase,
    PromotePromptVersionUseCase,
    RegisterPromptTemplateUseCase,
    RegisterPromptVersionUseCase,
    UpdatePromptTemplateUseCase,
)
from app.modules.ai_platform.application.use_cases.resolve_active_prompt_use_case import (
    ResolveActivePromptForTemplateKeyUseCase,
)
from app.modules.ai_platform.infrastructure.unit_of_work import AIPlatformUnitOfWork

ContainerDep = Annotated[Container, Depends(get_container)]


def get_ai_platform_uow(container: ContainerDep) -> AIPlatformUnitOfWork:
    return AIPlatformUnitOfWork(container.db_session_factory)


AIPlatformUowDep = Annotated[AIPlatformUnitOfWork, Depends(get_ai_platform_uow)]


def get_resolve_active_prompt_use_case(
    uow: AIPlatformUowDep,
) -> ResolveActivePromptForTemplateKeyUseCase:
    return ResolveActivePromptForTemplateKeyUseCase(uow)


def get_register_model_use_case(uow: AIPlatformUowDep) -> RegisterModelUseCase:
    return RegisterModelUseCase(uow)


def get_list_models_use_case(uow: AIPlatformUowDep) -> ListModelsUseCase:
    return ListModelsUseCase(uow)


def get_register_model_version_use_case(uow: AIPlatformUowDep) -> RegisterModelVersionUseCase:
    return RegisterModelVersionUseCase(uow)


def get_list_model_versions_use_case(uow: AIPlatformUowDep) -> ListModelVersionsUseCase:
    return ListModelVersionsUseCase(uow)


def get_promote_model_version_use_case(uow: AIPlatformUowDep) -> PromoteModelVersionUseCase:
    return PromoteModelVersionUseCase(uow)


def get_register_prompt_template_use_case(
    uow: AIPlatformUowDep,
) -> RegisterPromptTemplateUseCase:
    return RegisterPromptTemplateUseCase(uow)


def get_list_prompt_templates_use_case(uow: AIPlatformUowDep) -> ListPromptTemplatesUseCase:
    return ListPromptTemplatesUseCase(uow)


def get_register_prompt_version_use_case(uow: AIPlatformUowDep) -> RegisterPromptVersionUseCase:
    return RegisterPromptVersionUseCase(uow)


def get_list_prompt_versions_use_case(uow: AIPlatformUowDep) -> ListPromptVersionsUseCase:
    return ListPromptVersionsUseCase(uow)


def get_promote_prompt_version_use_case(uow: AIPlatformUowDep) -> PromotePromptVersionUseCase:
    return PromotePromptVersionUseCase(uow)


def get_update_prompt_template_use_case(uow: AIPlatformUowDep) -> UpdatePromptTemplateUseCase:
    return UpdatePromptTemplateUseCase(uow)


def get_delete_prompt_template_use_case(uow: AIPlatformUowDep) -> DeletePromptTemplateUseCase:
    return DeletePromptTemplateUseCase(uow)


def get_approve_prompt_version_use_case(uow: AIPlatformUowDep) -> ApprovePromptVersionUseCase:
    return ApprovePromptVersionUseCase(uow)


def get_reject_prompt_version_use_case(uow: AIPlatformUowDep) -> RejectPromptVersionUseCase:
    return RejectPromptVersionUseCase(uow)


def get_rollback_prompt_version_use_case(uow: AIPlatformUowDep) -> RollbackPromptVersionUseCase:
    return RollbackPromptVersionUseCase(uow)


def get_preview_prompt_version_use_case(uow: AIPlatformUowDep) -> PreviewPromptVersionUseCase:
    return PreviewPromptVersionUseCase(uow)


def get_diff_prompt_versions_use_case(uow: AIPlatformUowDep) -> DiffPromptVersionsUseCase:
    return DiffPromptVersionsUseCase(uow)


def get_prompt_history_use_case(uow: AIPlatformUowDep) -> GetPromptHistoryUseCase:
    return GetPromptHistoryUseCase(uow)
