"""In-memory fakes for AI Platform application-layer unit tests.

`AIPlatformUnitOfWork` (infrastructure) is a concrete class, not a port —
the same documented DIP gap Identity's own fakes note — so these fakes
duck-type its surface rather than formally implementing an interface.
Test files are excluded from `mypy --strict` (`pyproject.toml`).
"""

from types import TracebackType
from uuid import UUID

from app.domain.audit_log_entry import AuditLogEntry
from app.modules.ai_platform.domain.entities import (
    AIModel,
    ModelVersion,
    PromptAuditEntry,
    PromptTemplate,
    PromptVersion,
)
from app.modules.ai_platform.domain.enums import RolloutStatus


class FakeAIModelRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, AIModel] = {}

    async def get_by_id(self, entity_id: UUID) -> AIModel | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: AIModel) -> AIModel:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_name_provider(self, name: str, provider: str) -> AIModel | None:
        return next(
            (m for m in self.by_id.values() if m.name == name and m.provider == provider), None
        )

    async def list_all(self) -> list[AIModel]:
        return list(self.by_id.values())


class FakeModelVersionRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, ModelVersion] = {}

    async def get_by_id(self, entity_id: UUID) -> ModelVersion | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: ModelVersion) -> ModelVersion:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_model_and_label(
        self, model_id: UUID, version_label: str
    ) -> ModelVersion | None:
        return next(
            (
                v
                for v in self.by_id.values()
                if v.model_id == model_id and v.version_label == version_label
            ),
            None,
        )

    async def list_for_model(self, model_id: UUID) -> list[ModelVersion]:
        return [v for v in self.by_id.values() if v.model_id == model_id]

    async def list_active_by_capability(self, capability_tag: str) -> list[ModelVersion]:
        return [v for v in self.by_id.values() if v.status == RolloutStatus.ACTIVE]

    async def save(self, entity: ModelVersion) -> None:
        self.by_id[entity.id] = entity


class FakePromptTemplateRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, PromptTemplate] = {}

    async def get_by_id(self, entity_id: UUID) -> PromptTemplate | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: PromptTemplate) -> PromptTemplate:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_key(self, key: str) -> PromptTemplate | None:
        return next((t for t in self.by_id.values() if t.key == key), None)

    async def list_all(self) -> list[PromptTemplate]:
        return list(self.by_id.values())

    async def save(self, entity: PromptTemplate) -> None:
        self.by_id[entity.id] = entity


class FakePromptVersionRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, PromptVersion] = {}

    async def get_by_id(self, entity_id: UUID) -> PromptVersion | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: PromptVersion) -> PromptVersion:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_template_and_label(
        self, template_id: UUID, version_label: str
    ) -> PromptVersion | None:
        return next(
            (
                v
                for v in self.by_id.values()
                if v.template_id == template_id and v.version_label == version_label
            ),
            None,
        )

    async def list_for_template(self, template_id: UUID) -> list[PromptVersion]:
        return [v for v in self.by_id.values() if v.template_id == template_id]

    async def get_active_for_template(self, template_id: UUID) -> PromptVersion | None:
        return next(
            (
                v
                for v in self.by_id.values()
                if v.template_id == template_id and v.status == RolloutStatus.ACTIVE
            ),
            None,
        )

    async def save(self, entity: PromptVersion) -> None:
        self.by_id[entity.id] = entity


class FakePromptAuditEntryRepository:
    def __init__(self) -> None:
        self.entries: list[PromptAuditEntry] = []

    async def get_by_id(self, entity_id: UUID) -> PromptAuditEntry | None:
        return next((e for e in self.entries if e.id == entity_id), None)

    async def add(self, entity: PromptAuditEntry) -> PromptAuditEntry:
        self.entries.append(entity)
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.entries = [e for e in self.entries if e.id != entity_id]

    async def list_for_template(self, template_id: UUID) -> list[PromptAuditEntry]:
        return sorted(
            (e for e in self.entries if e.template_id == template_id), key=lambda e: e.created_at
        )


class FakeAuditLogRepository:
    def __init__(self) -> None:
        self.entries: list[AuditLogEntry] = []

    async def get_by_id(self, entity_id: UUID) -> AuditLogEntry | None:
        return next((e for e in self.entries if e.id == entity_id), None)

    async def add(self, entity: AuditLogEntry) -> AuditLogEntry:
        self.entries.append(entity)
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.entries = [e for e in self.entries if e.id != entity_id]

    async def list_for_actor(self, actor_id: UUID, *, since=None) -> list[AuditLogEntry]:
        return [e for e in self.entries if e.actor_id == actor_id]


class FakeAIPlatformUnitOfWork:
    """Duck-types `AIPlatformUnitOfWork`'s surface with in-memory repositories."""

    def __init__(self) -> None:
        self.models = FakeAIModelRepository()
        self.model_versions = FakeModelVersionRepository()
        self.prompt_templates = FakePromptTemplateRepository()
        self.prompt_versions = FakePromptVersionRepository()
        self.prompt_audit_entries = FakePromptAuditEntryRepository()
        self.audit_logs = FakeAuditLogRepository()
        self.committed = False

    async def __aenter__(self) -> "FakeAIPlatformUnitOfWork":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    async def commit(self) -> None:
        self.committed = True

    async def rollback(self) -> None:
        pass
