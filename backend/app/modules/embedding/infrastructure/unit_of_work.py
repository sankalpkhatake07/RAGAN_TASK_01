"""Embedding module's Unit of Work: one transactional boundary exposing
every repository a use case might need, all bound to the same session.
"""

from app.infrastructure.db.audit_log_repository import AuditLogRepository
from app.infrastructure.db.uow import SqlAlchemyUnitOfWork
from app.modules.embedding.infrastructure.repositories import (
    EmbeddingJobRepository,
    EmbeddingRepository,
    EmbeddingVersionRepository,
)


class EmbeddingUnitOfWork(SqlAlchemyUnitOfWork):
    """Adds lazily-constructed, session-bound embedding repositories."""

    @property
    def versions(self) -> EmbeddingVersionRepository:
        return EmbeddingVersionRepository(self.session)

    @property
    def jobs(self) -> EmbeddingJobRepository:
        return EmbeddingJobRepository(self.session)

    @property
    def embeddings(self) -> EmbeddingRepository:
        return EmbeddingRepository(self.session)

    @property
    def audit_logs(self) -> AuditLogRepository:
        return AuditLogRepository(self.session)
