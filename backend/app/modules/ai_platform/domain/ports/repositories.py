"""Repository ports for every AI Platform aggregate.

Each extends the generic `RepositoryPort[EntityT]` from Milestone 1
(`app.domain.ports.repository`) with domain-meaningful methods
(CODING_STANDARDS.md §14) — no generic CRUD passthroughs beyond the
primitive get/add/delete the base already defines.
"""

from abc import abstractmethod
from uuid import UUID

from app.domain.ports.repository import RepositoryPort
from app.modules.ai_platform.domain.entities import (
    AIModel,
    ModelVersion,
    PromptAuditEntry,
    PromptTemplate,
    PromptVersion,
)


class AIModelRepositoryPort(RepositoryPort[AIModel]):
    @abstractmethod
    async def get_by_name_provider(self, name: str, provider: str) -> AIModel | None: ...

    @abstractmethod
    async def list_all(self) -> list[AIModel]: ...


class ModelVersionRepositoryPort(RepositoryPort[ModelVersion]):
    @abstractmethod
    async def get_by_model_and_label(
        self, model_id: UUID, version_label: str
    ) -> ModelVersion | None: ...

    @abstractmethod
    async def list_for_model(self, model_id: UUID) -> list[ModelVersion]:
        """Return every version registered under `model_id`, newest first."""

    @abstractmethod
    async def list_active_by_capability(self, capability_tag: str) -> list[ModelVersion]:
        """Return every `active` version whose parent `AIModel` carries
        `capability_tag` — the read path a future consumer (Milestone 7's
        Multi-LLM Gateway) uses to resolve routing candidates."""

    @abstractmethod
    async def save(self, entity: ModelVersion) -> None:
        """Persist mutations to an already-tracked version (status, promoted_at)."""


class PromptTemplateRepositoryPort(RepositoryPort[PromptTemplate]):
    @abstractmethod
    async def get_by_key(self, key: str) -> PromptTemplate | None: ...

    @abstractmethod
    async def list_all(self) -> list[PromptTemplate]: ...


class PromptVersionRepositoryPort(RepositoryPort[PromptVersion]):
    @abstractmethod
    async def get_by_template_and_label(
        self, template_id: UUID, version_label: str
    ) -> PromptVersion | None: ...

    @abstractmethod
    async def list_for_template(self, template_id: UUID) -> list[PromptVersion]:
        """Return every version registered under `template_id`, newest first."""

    @abstractmethod
    async def get_active_for_template(self, template_id: UUID) -> PromptVersion | None:
        """Return the single `active` version for `template_id`, if any —
        used both to resolve a prompt for generation and to enforce the
        "at most one active version per template" invariant on promotion."""

    @abstractmethod
    async def save(self, entity: PromptVersion) -> None:
        """Persist mutations to an already-tracked version (status,
        promoted_at, approval_status, approved_by, approved_at)."""

    @abstractmethod
    async def count_by_status(self) -> dict[str, int]:
        """Counts grouped by rollout `status` — Analytics' Prompt Metrics
        metric (Milestone 12), published for `app.modules.analytics`."""


class PromptAuditEntryRepositoryPort(RepositoryPort[PromptAuditEntry]):
    @abstractmethod
    async def list_for_template(self, template_id: UUID) -> list[PromptAuditEntry]:
        """Every audit entry for `template_id`, ordered by `created_at`
        ascending — the Version History / rollback UI's data source."""
