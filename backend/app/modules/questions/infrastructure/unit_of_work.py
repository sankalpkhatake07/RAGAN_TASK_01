from app.infrastructure.db.audit_log_repository import AuditLogRepository
from app.infrastructure.db.uow import SqlAlchemyUnitOfWork
from app.modules.questions.infrastructure.repositories import (
    QuestionFeedbackRepository,
    QuestionRepository,
)


class QuestionsUnitOfWork(SqlAlchemyUnitOfWork):
    @property
    def questions(self) -> QuestionRepository:
        return QuestionRepository(self.session)

    @property
    def feedback(self) -> QuestionFeedbackRepository:
        return QuestionFeedbackRepository(self.session)

    @property
    def audit_logs(self) -> AuditLogRepository:
        return AuditLogRepository(self.session)
