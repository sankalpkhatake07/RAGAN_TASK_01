"""Cancel a pending workflow execution (`DELETE
/workflow/executions/{execution_id}`)."""

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.workflow.application.dtos import CancelWorkflowExecutionRequest
from app.modules.workflow.domain.enums import AuditAction
from app.modules.workflow.domain.exceptions import (
    WorkflowExecutionNotCancellableError,
    WorkflowExecutionNotFoundError,
)
from app.modules.workflow.infrastructure.unit_of_work import WorkflowUnitOfWork


class CancelWorkflowExecutionUseCase(UseCase[CancelWorkflowExecutionRequest, None]):
    def __init__(self, uow: WorkflowUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: CancelWorkflowExecutionRequest) -> None:
        async with self._uow:
            execution = await self._uow.workflow_executions.get_by_id_for_tenant(
                request.execution_id, tenant_id=request.tenant_id
            )
            if execution is None or execution.created_by != request.actor_id:
                raise WorkflowExecutionNotFoundError(
                    f"Workflow execution {request.execution_id} not found"
                )

            try:
                execution.cancel()
            except ValueError as exc:
                raise WorkflowExecutionNotCancellableError(str(exc)) from exc

            await self._uow.workflow_executions.save(execution)
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=request.tenant_id,
                    actor_id=request.actor_id,
                    action=AuditAction.WORKFLOW_CANCELLED.value,
                    target_type="workflow_execution",
                    target_id=execution.id,
                )
            )
            await self._uow.commit()
