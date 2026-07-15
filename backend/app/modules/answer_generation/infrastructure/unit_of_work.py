"""Answer Generation module's Unit of Work."""

from app.infrastructure.db.audit_log_repository import AuditLogRepository
from app.infrastructure.db.uow import SqlAlchemyUnitOfWork
from app.modules.answer_generation.infrastructure.repositories import AnswerRepository


class AnswerGenerationUnitOfWork(SqlAlchemyUnitOfWork):
    @property
    def answers(self) -> AnswerRepository:
        return AnswerRepository(self.session)

    @property
    def audit_logs(self) -> AuditLogRepository:
        return AuditLogRepository(self.session)
