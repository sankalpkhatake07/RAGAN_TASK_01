"""Poll a workflow execution's status/result (`GET
/workflow/executions/{execution_id}`)."""

from typing import cast

from app.application.use_case import UseCase
from app.modules.workflow.application.dtos import (
    GetWorkflowExecutionRequest,
    WorkflowExecutionDetail,
)
from app.modules.workflow.application.mapping import to_execution_summary
from app.modules.workflow.domain.exceptions import WorkflowExecutionNotFoundError
from app.modules.workflow.infrastructure.unit_of_work import WorkflowUnitOfWork


class GetWorkflowExecutionUseCase(UseCase[GetWorkflowExecutionRequest, WorkflowExecutionDetail]):
    def __init__(self, uow: WorkflowUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: GetWorkflowExecutionRequest) -> WorkflowExecutionDetail:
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

            snapshot = execution.state_snapshot
            return WorkflowExecutionDetail(
                execution=to_execution_summary(execution),
                metadata=cast("dict[str, object]", snapshot.get("metadata") or {}),
                citations=cast("list[dict[str, object]]", snapshot.get("citations", [])),
                diagram_requests=cast(
                    "list[dict[str, object]]", snapshot.get("diagram_requests", [])
                ),
                confidence=float(cast("float", snapshot.get("confidence", 0.0))),
                errors=cast("list[dict[str, object]]", snapshot.get("errors", [])),
            )
