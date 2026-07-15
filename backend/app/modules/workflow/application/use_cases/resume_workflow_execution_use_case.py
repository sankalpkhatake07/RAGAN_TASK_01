"""Resume a failed/degraded workflow execution (`POST
/workflow/executions/{execution_id}/resume`) — Resume Support. Re-runs
the compiled graph seeded from the execution's last persisted
`state_snapshot` rather than a blank state, so nodes that already ran
successfully see their prior output as context (an idempotent replay,
not a true partial-graph resume — this milestone's nodes have no side
effects beyond the retrieval read, so replay is safe).
"""

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.workflow.application.dtos import (
    ResumeWorkflowExecutionRequest,
    WorkflowExecutionDetail,
)
from app.modules.workflow.application.use_cases.execute_workflow_use_case import (
    ExecuteWorkflowUseCase,
)
from app.modules.workflow.domain.enums import AuditAction
from app.modules.workflow.domain.exceptions import (
    WorkflowExecutionNotFoundError,
    WorkflowExecutionNotResumableError,
)
from app.modules.workflow.infrastructure.unit_of_work import WorkflowUnitOfWork


class ResumeWorkflowExecutionUseCase(
    UseCase[ResumeWorkflowExecutionRequest, WorkflowExecutionDetail]
):
    def __init__(self, uow: WorkflowUnitOfWork, executor: ExecuteWorkflowUseCase) -> None:
        self._uow = uow
        self._executor = executor

    async def execute(self, request: ResumeWorkflowExecutionRequest) -> WorkflowExecutionDetail:
        async with self._uow:
            execution = await self._uow.workflow_executions.get_by_id_for_tenant(
                request.execution_id, tenant_id=request.tenant_id
            )
            if execution is None or execution.created_by != request.actor_id:
                raise WorkflowExecutionNotFoundError(
                    f"Workflow execution {request.execution_id} not found"
                )

            try:
                execution.resume()
            except ValueError as exc:
                raise WorkflowExecutionNotResumableError(str(exc)) from exc
            execution.start_processing()

            await self._uow.workflow_executions.save(execution)
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=request.tenant_id,
                    actor_id=request.actor_id,
                    action=AuditAction.WORKFLOW_RESUMED.value,
                    target_type="workflow_execution",
                    target_id=execution.id,
                )
            )
            await self._uow.commit()

        seed_state: dict[str, object] = dict(execution.state_snapshot) or {
            "question": execution.question,
            "conversation_history": list(execution.conversation_history),
            "tenant_id": str(execution.tenant_id) if execution.tenant_id else None,
            "actor_id": str(execution.created_by),
            "completed_nodes": [],
            "errors": [],
        }
        seed_state["errors"] = []
        return await self._executor.run(execution, seed_state)
