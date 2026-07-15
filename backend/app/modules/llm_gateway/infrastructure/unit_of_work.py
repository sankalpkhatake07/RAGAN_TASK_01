"""LLM Gateway module's Unit of Work."""

from app.infrastructure.db.audit_log_repository import AuditLogRepository
from app.infrastructure.db.uow import SqlAlchemyUnitOfWork
from app.modules.llm_gateway.infrastructure.repositories import LLMRequestLogRepository


class LLMGatewayUnitOfWork(SqlAlchemyUnitOfWork):
    @property
    def request_logs(self) -> LLMRequestLogRepository:
        return LLMRequestLogRepository(self.session)

    @property
    def audit_logs(self) -> AuditLogRepository:
        return AuditLogRepository(self.session)
