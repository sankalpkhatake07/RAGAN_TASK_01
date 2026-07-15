"""Retrieval module's Unit of Work: one transactional boundary exposing
every repository a use case might need, all bound to the same session.
"""

from app.infrastructure.db.audit_log_repository import AuditLogRepository
from app.infrastructure.db.uow import SqlAlchemyUnitOfWork
from app.modules.retrieval.infrastructure.repositories import (
    RetrievalLogRepository,
    SearchQueryRepository,
)


class RetrievalUnitOfWork(SqlAlchemyUnitOfWork):
    @property
    def search_queries(self) -> SearchQueryRepository:
        return SearchQueryRepository(self.session)

    @property
    def retrieval_logs(self) -> RetrievalLogRepository:
        return RetrievalLogRepository(self.session)

    @property
    def audit_logs(self) -> AuditLogRepository:
        return AuditLogRepository(self.session)
