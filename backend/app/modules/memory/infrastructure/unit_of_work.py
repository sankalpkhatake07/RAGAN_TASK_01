"""Memory module's Unit of Work."""

from app.infrastructure.db.audit_log_repository import AuditLogRepository
from app.infrastructure.db.uow import SqlAlchemyUnitOfWork
from app.modules.memory.infrastructure.repositories import MemoryItemRepository


class MemoryUnitOfWork(SqlAlchemyUnitOfWork):
    """Adds lazily-constructed, session-bound Memory repositories."""

    @property
    def memory_items(self) -> MemoryItemRepository:
        return MemoryItemRepository(self.session)

    @property
    def audit_logs(self) -> AuditLogRepository:
        return AuditLogRepository(self.session)
