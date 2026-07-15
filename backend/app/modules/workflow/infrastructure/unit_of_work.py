"""Workflow module's Unit of Work: one transactional boundary exposing
every repository a use case might need, all bound to the same session.
"""

from app.infrastructure.db.audit_log_repository import AuditLogRepository
from app.infrastructure.db.uow import SqlAlchemyUnitOfWork
from app.modules.workflow.infrastructure.repositories import (
    WorkflowExecutionRepository,
    WorkflowExecutionStepRepository,
)


class WorkflowUnitOfWork(SqlAlchemyUnitOfWork):
    @property
    def workflow_executions(self) -> WorkflowExecutionRepository:
        return WorkflowExecutionRepository(self.session)

    @property
    def workflow_execution_steps(self) -> WorkflowExecutionStepRepository:
        return WorkflowExecutionStepRepository(self.session)

    @property
    def audit_logs(self) -> AuditLogRepository:
        return AuditLogRepository(self.session)
