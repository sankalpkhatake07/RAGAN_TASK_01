"""SQLAlchemy repository adapters implementing every AI Platform
repository port.

Each extends Milestone 1's `BaseSQLAlchemyRepository` for the primitive
get/add/delete mechanics and adds the domain-meaningful queries its port
declares (CODING_STANDARDS.md §14).
"""

from uuid import UUID

from sqlalchemy import func, select

from app.infrastructure.db.repository import BaseSQLAlchemyRepository
from app.modules.ai_platform.domain.entities import (
    AIModel,
    ModelVersion,
    PromptAuditEntry,
    PromptTemplate,
    PromptVariable,
    PromptVersion,
)
from app.modules.ai_platform.domain.enums import ApprovalStatus, PromptCategory, RolloutStatus
from app.modules.ai_platform.domain.ports.repositories import (
    AIModelRepositoryPort,
    ModelVersionRepositoryPort,
    PromptAuditEntryRepositoryPort,
    PromptTemplateRepositoryPort,
    PromptVersionRepositoryPort,
)
from app.modules.ai_platform.infrastructure.models import (
    AIModelModel,
    ModelVersionModel,
    PromptAuditEntryModel,
    PromptTemplateModel,
    PromptVariableModel,
    PromptVersionModel,
)


class AIModelRepository(BaseSQLAlchemyRepository[AIModel, AIModelModel], AIModelRepositoryPort):
    model_type = AIModelModel

    def _to_entity(self, model: AIModelModel) -> AIModel:
        return AIModel(
            id=model.id,
            name=model.name,
            provider=model.provider,
            capability_tags=frozenset(model.capability_tags),
            created_at=model.created_at,
            updated_at=model.created_at,
        )

    def _to_model(self, entity: AIModel) -> AIModelModel:
        return AIModelModel(
            id=entity.id,
            name=entity.name,
            provider=entity.provider,
            capability_tags=sorted(entity.capability_tags),
        )

    async def get_by_name_provider(self, name: str, provider: str) -> AIModel | None:
        result = await self._session.execute(
            select(AIModelModel).where(AIModelModel.name == name, AIModelModel.provider == provider)
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def list_all(self) -> list[AIModel]:
        return await self._list_all()


class ModelVersionRepository(
    BaseSQLAlchemyRepository[ModelVersion, ModelVersionModel], ModelVersionRepositoryPort
):
    model_type = ModelVersionModel

    def _to_entity(self, model: ModelVersionModel) -> ModelVersion:
        return ModelVersion(
            id=model.id,
            model_id=model.model_id,
            version_label=model.version_label,
            cost_per_1k_tokens=model.cost_per_1k_tokens,
            status=RolloutStatus(model.status),
            promoted_at=model.promoted_at,
            created_at=model.created_at,
            updated_at=model.created_at,
        )

    def _to_model(self, entity: ModelVersion) -> ModelVersionModel:
        return ModelVersionModel(
            id=entity.id,
            model_id=entity.model_id,
            version_label=entity.version_label,
            cost_per_1k_tokens=entity.cost_per_1k_tokens,
            status=entity.status.value,
            promoted_at=entity.promoted_at,
        )

    async def get_by_model_and_label(
        self, model_id: UUID, version_label: str
    ) -> ModelVersion | None:
        result = await self._session.execute(
            select(ModelVersionModel).where(
                ModelVersionModel.model_id == model_id,
                ModelVersionModel.version_label == version_label,
            )
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def list_for_model(self, model_id: UUID) -> list[ModelVersion]:
        result = await self._session.execute(
            select(ModelVersionModel)
            .where(ModelVersionModel.model_id == model_id)
            .order_by(ModelVersionModel.created_at.desc())
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def list_active_by_capability(self, capability_tag: str) -> list[ModelVersion]:
        """Active model versions whose parent model carries `capability_tag`.

        The registry is metadata-scale (a handful of models/versions, not
        per-request data), so `capability_tags` membership is filtered in
        Python after a bounded, indexed `status`-filtered query rather
        than via a dialect-specific JSON-containment SQL expression — a
        deliberate simplicity/portability tradeoff at this data volume.
        """

        result = await self._session.execute(
            select(ModelVersionModel, AIModelModel)
            .join(AIModelModel, ModelVersionModel.model_id == AIModelModel.id)
            .where(ModelVersionModel.status == RolloutStatus.ACTIVE.value)
        )
        return [
            self._to_entity(version_model)
            for version_model, model_model in result.all()
            if capability_tag in model_model.capability_tags
        ]

    async def save(self, entity: ModelVersion) -> None:
        model = await self._session.get(ModelVersionModel, entity.id)
        if model is not None:
            model.status = entity.status.value
            model.promoted_at = entity.promoted_at
        await self._session.flush()


class PromptTemplateRepository(
    BaseSQLAlchemyRepository[PromptTemplate, PromptTemplateModel], PromptTemplateRepositoryPort
):
    model_type = PromptTemplateModel

    def _to_entity(self, model: PromptTemplateModel) -> PromptTemplate:
        return PromptTemplate(
            id=model.id,
            key=model.key,
            description=model.description,
            category=PromptCategory(model.category),
            target_capability_tags=frozenset(model.target_capability_tags),
            created_at=model.created_at,
            updated_at=model.created_at,
        )

    def _to_model(self, entity: PromptTemplate) -> PromptTemplateModel:
        return PromptTemplateModel(
            id=entity.id,
            key=entity.key,
            description=entity.description,
            category=entity.category.value,
            target_capability_tags=sorted(entity.target_capability_tags),
        )

    async def get_by_key(self, key: str) -> PromptTemplate | None:
        result = await self._session.execute(
            select(PromptTemplateModel).where(PromptTemplateModel.key == key)
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def list_all(self) -> list[PromptTemplate]:
        return await self._list_all()

    async def save(self, entity: PromptTemplate) -> None:
        model = await self._session.get(PromptTemplateModel, entity.id)
        if model is not None:
            model.description = entity.description
            model.category = entity.category.value
            model.target_capability_tags = sorted(entity.target_capability_tags)
        await self._session.flush()


class PromptVersionRepository(
    BaseSQLAlchemyRepository[PromptVersion, PromptVersionModel], PromptVersionRepositoryPort
):
    model_type = PromptVersionModel

    def _to_entity(self, model: PromptVersionModel) -> PromptVersion:
        return PromptVersion(
            id=model.id,
            template_id=model.template_id,
            version_label=model.version_label,
            body=model.body,
            variables=[],  # populated by `_load_variables` — a session read
            status=RolloutStatus(model.status),
            promoted_at=model.promoted_at,
            approval_status=ApprovalStatus(model.approval_status),
            approved_by=model.approved_by,
            approved_at=model.approved_at,
            created_at=model.created_at,
            updated_at=model.created_at,
        )

    def _to_model(self, entity: PromptVersion) -> PromptVersionModel:
        return PromptVersionModel(
            id=entity.id,
            template_id=entity.template_id,
            version_label=entity.version_label,
            body=entity.body,
            status=entity.status.value,
            promoted_at=entity.promoted_at,
            approval_status=entity.approval_status.value,
            approved_by=entity.approved_by,
            approved_at=entity.approved_at,
        )

    async def _load_variables(self, prompt_version_id: UUID) -> list[PromptVariable]:
        result = await self._session.execute(
            select(PromptVariableModel).where(
                PromptVariableModel.prompt_version_id == prompt_version_id
            )
        )
        return [
            PromptVariable(
                id=row.id,
                prompt_version_id=row.prompt_version_id,
                name=row.name,
                is_required=row.is_required,
                default_value=row.default_value,
                description=row.description,
                created_at=row.created_at,
                updated_at=row.created_at,
            )
            for row in result.scalars().all()
        ]

    async def add(self, entity: PromptVersion) -> PromptVersion:
        model = self._to_model(entity)
        self._session.add(model)
        await self._session.flush()
        for variable in entity.variables:
            self._session.add(
                PromptVariableModel(
                    id=variable.id,
                    prompt_version_id=model.id,
                    name=variable.name,
                    is_required=variable.is_required,
                    default_value=variable.default_value,
                    description=variable.description,
                )
            )
        await self._session.flush()
        entity_with_variables = self._to_entity(model)
        entity_with_variables.variables = list(entity.variables)
        return entity_with_variables

    async def get_by_id(self, entity_id: UUID) -> PromptVersion | None:
        model = await self._session.get(PromptVersionModel, entity_id)
        if model is None:
            return None
        entity = self._to_entity(model)
        entity.variables = await self._load_variables(entity_id)
        return entity

    async def get_by_template_and_label(
        self, template_id: UUID, version_label: str
    ) -> PromptVersion | None:
        result = await self._session.execute(
            select(PromptVersionModel).where(
                PromptVersionModel.template_id == template_id,
                PromptVersionModel.version_label == version_label,
            )
        )
        model = result.scalar_one_or_none()
        if model is None:
            return None
        entity = self._to_entity(model)
        entity.variables = await self._load_variables(model.id)
        return entity

    async def list_for_template(self, template_id: UUID) -> list[PromptVersion]:
        result = await self._session.execute(
            select(PromptVersionModel)
            .where(PromptVersionModel.template_id == template_id)
            .order_by(PromptVersionModel.created_at.desc())
        )
        entities = []
        for model in result.scalars().all():
            entity = self._to_entity(model)
            entity.variables = await self._load_variables(model.id)
            entities.append(entity)
        return entities

    async def get_active_for_template(self, template_id: UUID) -> PromptVersion | None:
        result = await self._session.execute(
            select(PromptVersionModel).where(
                PromptVersionModel.template_id == template_id,
                PromptVersionModel.status == RolloutStatus.ACTIVE.value,
            )
        )
        model = result.scalar_one_or_none()
        if model is None:
            return None
        entity = self._to_entity(model)
        entity.variables = await self._load_variables(model.id)
        return entity

    async def save(self, entity: PromptVersion) -> None:
        model = await self._session.get(PromptVersionModel, entity.id)
        if model is not None:
            model.status = entity.status.value
            model.promoted_at = entity.promoted_at
            model.approval_status = entity.approval_status.value
            model.approved_by = entity.approved_by
            model.approved_at = entity.approved_at
        await self._session.flush()

    async def count_by_status(self) -> dict[str, int]:
        result = await self._session.execute(
            select(PromptVersionModel.status, func.count()).group_by(PromptVersionModel.status)
        )
        return {status: count for status, count in result.all()}


class PromptAuditEntryRepository(
    BaseSQLAlchemyRepository[PromptAuditEntry, PromptAuditEntryModel],
    PromptAuditEntryRepositoryPort,
):
    model_type = PromptAuditEntryModel

    def _to_entity(self, model: PromptAuditEntryModel) -> PromptAuditEntry:
        return PromptAuditEntry(
            id=model.id,
            template_id=model.template_id,
            version_id=model.version_id,
            action=model.action,
            actor_id=model.actor_id,
            previous_status=model.previous_status,
            new_status=model.new_status,
            diff=model.diff,
            created_at=model.created_at,
            updated_at=model.created_at,
        )

    def _to_model(self, entity: PromptAuditEntry) -> PromptAuditEntryModel:
        return PromptAuditEntryModel(
            id=entity.id,
            template_id=entity.template_id,
            version_id=entity.version_id,
            action=entity.action,
            actor_id=entity.actor_id,
            previous_status=entity.previous_status,
            new_status=entity.new_status,
            diff=entity.diff,
        )

    async def list_for_template(self, template_id: UUID) -> list[PromptAuditEntry]:
        result = await self._session.execute(
            select(PromptAuditEntryModel)
            .where(PromptAuditEntryModel.template_id == template_id)
            .order_by(PromptAuditEntryModel.created_at.asc())
        )
        return [self._to_entity(model) for model in result.scalars().all()]
