"""Entity -> DTO mapping for the workflow application layer."""

from app.modules.workflow.application.dtos import WorkflowExecutionSummary
from app.modules.workflow.domain.entities import WorkflowExecution


def to_execution_summary(execution: WorkflowExecution) -> WorkflowExecutionSummary:
    return WorkflowExecutionSummary(
        id=execution.id,
        status=execution.status.value,
        question=execution.question,
        workflow_version=execution.workflow_version,
        retry_count=execution.retry_count,
        completed_nodes=list(execution.completed_nodes),
        is_cancelled=execution.is_cancelled,
        created_at=execution.created_at,
        updated_at=execution.updated_at,
        completed_at=execution.completed_at,
    )
