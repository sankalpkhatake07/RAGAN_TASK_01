from app.infrastructure.db.audit_log_repository import AuditLogRepository
from app.infrastructure.db.uow import SqlAlchemyUnitOfWork
from app.modules.knowledge_base.infrastructure.repositories import DocumentRepository


class KnowledgeBaseUnitOfWork(SqlAlchemyUnitOfWork):
    @property
    def documents(self) -> DocumentRepository:
        return DocumentRepository(self.session)

    @property
    def audit_logs(self) -> AuditLogRepository:
        return AuditLogRepository(self.session)
