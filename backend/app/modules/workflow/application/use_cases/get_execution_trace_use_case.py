"""Fetch the per-node Execution Trace for a workflow execution (`GET
/workflow/executions/{execution_id}/trace`)."""

from app.application.use_case import UseCase
from app.modules.workflow.application.dtos import (
    ExecutionTraceResponse,
    ExecutionTraceStep,
    GetExecutionTraceRequest,
)
from app.modules.workflow.domain.exceptions import WorkflowExecutionNotFoundError
from app.modules.workflow.infrastructure.unit_of_work import WorkflowUnitOfWork


class GetExecutionTraceUseCase(UseCase[GetExecutionTraceRequest, ExecutionTraceResponse]):
    def __init__(self, uow: WorkflowUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: GetExecutionTraceRequest) -> ExecutionTraceResponse:
        async with self._uow:
            execution = await self._uow.workflow_executions.get_by_id_for_tenant(
                request.execution_id, tenant_id=request.tenant_id
            )
            if execution is None or (
                execution.created_by != request.actor_id and not request.can_view_any
            ):
                raise WorkflowExecutionNotFoundError(
                    f"Workflow execution {request.execution_id} not found"
                )

            steps = await self._uow.workflow_execution_steps.list_for_execution(
                request.execution_id
            )
            return ExecutionTraceResponse(
                execution_id=execution.id,
                steps=[
                    ExecutionTraceStep(
                        node_name=step.node_name,
                        sequence_number=step.sequence_number,
                        status=step.status,
                        latency_ms=step.latency_ms,
                        retry_count=step.retry_count,
                        error_message=step.error_message,
                    )
                    for step in steps
                ],
            )
