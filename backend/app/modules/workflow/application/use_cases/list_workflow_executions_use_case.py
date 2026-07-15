"""List/history of a user's workflow executions (`GET
/workflow/executions`)."""

from app.application.use_case import UseCase
from app.domain.enums import ProcessingStatus
from app.modules.workflow.application.dtos import (
    ListWorkflowExecutionsRequest,
    WorkflowExecutionSummary,
)
from app.modules.workflow.application.mapping import to_execution_summary
from app.modules.workflow.infrastructure.unit_of_work import WorkflowUnitOfWork


class ListWorkflowExecutionsUseCase(
    UseCase[ListWorkflowExecutionsRequest, list[WorkflowExecutionSummary]]
):
    def __init__(self, uow: WorkflowUnitOfWork) -> None:
        self._uow = uow

    async def execute(
        self, request: ListWorkflowExecutionsRequest
    ) -> list[WorkflowExecutionSummary]:
        status = ProcessingStatus(request.status) if request.status else None
        async with self._uow:
            executions = await self._uow.workflow_executions.list_for_user(
                request.actor_id,
                tenant_id=request.tenant_id,
                status=status,
                limit=request.limit,
                cursor=request.cursor,
            )
            return [to_execution_summary(execution) for execution in executions]
