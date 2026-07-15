"""AI Platform module's Unit of Work: one transactional boundary exposing
every repository a use case might need, all bound to the same session.

Extends Milestone 1's `SqlAlchemyUnitOfWork` rather than reinventing
transaction management (matching `app.modules.identity.infrastructure.
unit_of_work.IdentityUnitOfWork`'s established pattern) — and, like
Identity, exposes `.audit_logs` backed by the foundation-level, shared
`AuditLogRepository` (relocated there in this milestone specifically so a
second module could depend on it without importing Identity's internals).
"""

from app.infrastructure.db.audit_log_repository import AuditLogRepository
from app.infrastructure.db.uow import SqlAlchemyUnitOfWork
from app.modules.ai_platform.infrastructure.repositories import (
    AIModelRepository,
    ModelVersionRepository,
    PromptAuditEntryRepository,
    PromptTemplateRepository,
    PromptVersionRepository,
)


class AIPlatformUnitOfWork(SqlAlchemyUnitOfWork):
    """Adds lazily-constructed, session-bound AI Platform repositories."""

    @property
    def models(self) -> AIModelRepository:
        return AIModelRepository(self.session)

    @property
    def model_versions(self) -> ModelVersionRepository:
        return ModelVersionRepository(self.session)

    @property
    def prompt_templates(self) -> PromptTemplateRepository:
        return PromptTemplateRepository(self.session)

    @property
    def prompt_versions(self) -> PromptVersionRepository:
        return PromptVersionRepository(self.session)

    @property
    def prompt_audit_entries(self) -> PromptAuditEntryRepository:
        return PromptAuditEntryRepository(self.session)

    @property
    def audit_logs(self) -> AuditLogRepository:
        return AuditLogRepository(self.session)
