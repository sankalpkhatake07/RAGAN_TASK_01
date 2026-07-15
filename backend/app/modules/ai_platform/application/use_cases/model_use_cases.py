"""Model Registry use cases (`AI_PLATFORM.md` §1).

Each use case owns exactly one `AIPlatformUnitOfWork` transaction and
writes its audit trail inside it (CODING_STANDARDS.md §19), mirroring the
Identity module's established convention.
"""

from uuid import UUID

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.ai_platform.application.dtos import (
    ModelSummary,
    ModelVersionSummary,
    PromoteModelVersionRequest,
    RegisterModelRequest,
    RegisterModelVersionRequest,
)
from app.modules.ai_platform.domain.entities import AIModel, ModelVersion
from app.modules.ai_platform.domain.enums import AuditAction
from app.modules.ai_platform.domain.exceptions import (
    DuplicateModelError,
    DuplicateModelVersionError,
    ModelNotFoundError,
    ModelVersionNotFoundError,
)
from app.modules.ai_platform.infrastructure.unit_of_work import AIPlatformUnitOfWork


def _model_summary(model: AIModel) -> ModelSummary:
    return ModelSummary(
        id=model.id,
        name=model.name,
        provider=model.provider,
        capability_tags=model.capability_tags,
        created_at=model.created_at,
    )


def _version_summary(version: ModelVersion) -> ModelVersionSummary:
    return ModelVersionSummary(
        id=version.id,
        model_id=version.model_id,
        version_label=version.version_label,
        cost_per_1k_tokens=version.cost_per_1k_tokens,
        status=version.status,
        promoted_at=version.promoted_at,
        created_at=version.created_at,
    )


class RegisterModelUseCase(UseCase[RegisterModelRequest, ModelSummary]):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: RegisterModelRequest) -> ModelSummary:
        async with self._uow:
            existing = await self._uow.models.get_by_name_provider(request.name, request.provider)
            if existing is not None:
                raise DuplicateModelError(
                    f"Model '{request.name}' from provider '{request.provider}' "
                    "is already registered"
                )

            model = await self._uow.models.add(
                AIModel(
                    name=request.name,
                    provider=request.provider,
                    capability_tags=request.capability_tags,
                )
            )

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    actor_id=request.actor_id,
                    action=AuditAction.MODEL_REGISTERED.value,
                    target_type="ai_model",
                    target_id=model.id,
                    metadata={"name": model.name, "provider": model.provider},
                )
            )
            await self._uow.commit()
            return _model_summary(model)


class ListModelsUseCase(UseCase[None, list[ModelSummary]]):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: None = None) -> list[ModelSummary]:
        async with self._uow:
            models = await self._uow.models.list_all()
            return [_model_summary(model) for model in models]


class RegisterModelVersionUseCase(UseCase[RegisterModelVersionRequest, ModelVersionSummary]):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: RegisterModelVersionRequest) -> ModelVersionSummary:
        async with self._uow:
            model = await self._uow.models.get_by_id(request.model_id)
            if model is None:
                raise ModelNotFoundError(f"Model {request.model_id} not found")

            existing = await self._uow.model_versions.get_by_model_and_label(
                request.model_id, request.version_label
            )
            if existing is not None:
                raise DuplicateModelVersionError(
                    f"Version '{request.version_label}' already exists for model {model.id}"
                )

            version = await self._uow.model_versions.add(
                ModelVersion(
                    model_id=request.model_id,
                    version_label=request.version_label,
                    cost_per_1k_tokens=request.cost_per_1k_tokens,
                )
            )

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    actor_id=request.actor_id,
                    action=AuditAction.MODEL_VERSION_REGISTERED.value,
                    target_type="model_version",
                    target_id=version.id,
                    metadata={"model_id": str(model.id), "version_label": version.version_label},
                )
            )
            await self._uow.commit()
            return _version_summary(version)


class ListModelVersionsUseCase(UseCase[UUID, list[ModelVersionSummary]]):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: UUID) -> list[ModelVersionSummary]:
        async with self._uow:
            model = await self._uow.models.get_by_id(request)
            if model is None:
                raise ModelNotFoundError(f"Model {request} not found")

            versions = await self._uow.model_versions.list_for_model(request)
            return [_version_summary(version) for version in versions]


class PromoteModelVersionUseCase(UseCase[PromoteModelVersionRequest, ModelVersionSummary]):
    def __init__(self, uow: AIPlatformUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: PromoteModelVersionRequest) -> ModelVersionSummary:
        async with self._uow:
            version = await self._uow.model_versions.get_by_id(request.version_id)
            if version is None or version.model_id != request.model_id:
                raise ModelVersionNotFoundError(f"Model version {request.version_id} not found")

            previous_status = version.status
            version.promote(request.target_status)
            await self._uow.model_versions.save(version)

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    actor_id=request.actor_id,
                    action=AuditAction.MODEL_VERSION_PROMOTED.value,
                    target_type="model_version",
                    target_id=version.id,
                    metadata={
                        "from_status": previous_status.value,
                        "to_status": version.status.value,
                    },
                )
            )
            await self._uow.commit()
            return _version_summary(version)
