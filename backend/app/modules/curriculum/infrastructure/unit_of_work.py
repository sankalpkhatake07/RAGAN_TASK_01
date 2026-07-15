from app.infrastructure.db.audit_log_repository import AuditLogRepository
from app.infrastructure.db.uow import SqlAlchemyUnitOfWork
from app.modules.curriculum.infrastructure.repositories import CurriculumNodeRepository


class CurriculumUnitOfWork(SqlAlchemyUnitOfWork):
    @property
    def nodes(self) -> CurriculumNodeRepository:
        return CurriculumNodeRepository(self.session)

    @property
    def audit_logs(self) -> AuditLogRepository:
        return AuditLogRepository(self.session)
