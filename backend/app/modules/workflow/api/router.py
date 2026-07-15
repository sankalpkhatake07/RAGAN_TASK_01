"""Workflow API routes (design explanation — REST APIs).

Every handler: parse request via DTO, call exactly one application use
case, map the result to a response DTO (CODING_STANDARDS.md §13) — no
business logic, no direct repository/adapter access here.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.schemas.envelope import ResponseEnvelope, ResponseMeta
from app.core.container import Container
from app.domain.exceptions import RateLimitedError
from app.domain.value_objects import CorrelationId
from app.modules.identity.api.dependencies import CurrentPrincipalDep
from app.modules.identity.domain.ports.security import AccessTokenClaims
from app.modules.identity.domain.services.permissions import Permission
from app.modules.workflow.api.dependencies import (
    get_cancel_workflow_execution_use_case,
    get_execute_workflow_use_case,
    get_get_execution_trace_use_case,
    get_get_workflow_execution_use_case,
    get_list_workflow_executions_use_case,
    get_resume_workflow_execution_use_case,
)
from app.modules.workflow.api.schemas import (
    ExecuteWorkflowRequestSchema,
    ExecutionTraceResponseSchema,
    ExecutionTraceStepSchema,
    WorkflowExecutionDetailSchema,
    WorkflowExecutionSchema,
)
from app.modules.workflow.application.dtos import (
    CancelWorkflowExecutionRequest,
    ExecuteWorkflowRequest,
    GetExecutionTraceRequest,
    GetWorkflowExecutionRequest,
    ListWorkflowExecutionsRequest,
    ResumeWorkflowExecutionRequest,
    WorkflowExecutionDetail,
)
from app.modules.workflow.application.use_cases.cancel_workflow_execution_use_case import (
    CancelWorkflowExecutionUseCase,
)
from app.modules.workflow.application.use_cases.execute_workflow_use_case import (
    ExecuteWorkflowUseCase,
)
from app.modules.workflow.application.use_cases.get_execution_trace_use_case import (
    GetExecutionTraceUseCase,
)
from app.modules.workflow.application.use_cases.get_workflow_execution_use_case import (
    GetWorkflowExecutionUseCase,
)
from app.modules.workflow.application.use_cases.list_workflow_executions_use_case import (
    ListWorkflowExecutionsUseCase,
)
from app.modules.workflow.application.use_cases.resume_workflow_execution_use_case import (
    ResumeWorkflowExecutionUseCase,
)

router = APIRouter(prefix="/workflow", tags=["workflow"])


def _meta() -> ResponseMeta:
    correlation_id = CorrelationId.new()
    return ResponseMeta(correlation_id=str(correlation_id), request_id=str(correlation_id))


def _to_detail_schema(detail: WorkflowExecutionDetail) -> WorkflowExecutionDetailSchema:
    return WorkflowExecutionDetailSchema(
        execution=WorkflowExecutionSchema(
            id=detail.execution.id,
            status=detail.execution.status,
            question=detail.execution.question,
            workflow_version=detail.execution.workflow_version,
            retry_count=detail.execution.retry_count,
            completed_nodes=detail.execution.completed_nodes,
            is_cancelled=detail.execution.is_cancelled,
            created_at=detail.execution.created_at,
            updated_at=detail.execution.updated_at,
            completed_at=detail.execution.completed_at,
        ),
        metadata=detail.metadata,
        citations=detail.citations,
        diagram_requests=detail.diagram_requests,
        confidence=detail.confidence,
        errors=detail.errors,
    )


async def _enforce_workflow_rate_limit(request: Request, principal: CurrentPrincipalDep) -> None:
    container: Container = request.app.state.container
    result = await container.rate_limiter.check(
        f"workflow-execute:{principal.user_id}",
        max_requests=container.settings.workflow_rate_limit_per_user_per_minute,
        window_seconds=60,
    )
    if not result.allowed:
        raise RateLimitedError(
            "Workflow execution rate limit exceeded", retry_after_seconds=result.reset_after_seconds
        )


def _can_view_any(principal: AccessTokenClaims) -> bool:
    return Permission.WORKFLOW_EXECUTIONS_VIEW_ANY in principal.permissions


@router.post(
    "/executions",
    response_model=ResponseEnvelope[WorkflowExecutionDetailSchema],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_enforce_workflow_rate_limit)],
)
async def execute_workflow(
    body: ExecuteWorkflowRequestSchema,
    principal: CurrentPrincipalDep,
    use_case: Annotated[ExecuteWorkflowUseCase, Depends(get_execute_workflow_use_case)],
) -> ResponseEnvelope[WorkflowExecutionDetailSchema]:
    result = await use_case.execute(
        ExecuteWorkflowRequest(
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            question=body.question,
            conversation_history=[turn.model_dump() for turn in body.conversation_history],
        )
    )
    return ResponseEnvelope(data=_to_detail_schema(result), meta=_meta())


@router.get(
    "/executions/{execution_id}", response_model=ResponseEnvelope[WorkflowExecutionDetailSchema]
)
async def get_workflow_execution(
    execution_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: Annotated[GetWorkflowExecutionUseCase, Depends(get_get_workflow_execution_use_case)],
) -> ResponseEnvelope[WorkflowExecutionDetailSchema]:
    result = await use_case.execute(
        GetWorkflowExecutionRequest(
            execution_id=execution_id,
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            can_view_any=_can_view_any(principal),
        )
    )
    return ResponseEnvelope(data=_to_detail_schema(result), meta=_meta())


@router.get("/executions", response_model=ResponseEnvelope[list[WorkflowExecutionSchema]])
async def list_workflow_executions(
    principal: CurrentPrincipalDep,
    use_case: Annotated[
        ListWorkflowExecutionsUseCase, Depends(get_list_workflow_executions_use_case)
    ],
    status_filter: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    cursor: UUID | None = None,
) -> ResponseEnvelope[list[WorkflowExecutionSchema]]:
    results = await use_case.execute(
        ListWorkflowExecutionsRequest(
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            can_view_any=_can_view_any(principal),
            status=status_filter,
            limit=limit,
            cursor=cursor,
        )
    )
    return ResponseEnvelope(
        data=[
            WorkflowExecutionSchema(
                id=r.id,
                status=r.status,
                question=r.question,
                workflow_version=r.workflow_version,
                retry_count=r.retry_count,
                completed_nodes=r.completed_nodes,
                is_cancelled=r.is_cancelled,
                created_at=r.created_at,
                updated_at=r.updated_at,
                completed_at=r.completed_at,
            )
            for r in results
        ],
        meta=_meta(),
    )


@router.delete("/executions/{execution_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_workflow_execution(
    execution_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: Annotated[
        CancelWorkflowExecutionUseCase, Depends(get_cancel_workflow_execution_use_case)
    ],
) -> None:
    await use_case.execute(
        CancelWorkflowExecutionRequest(
            execution_id=execution_id, actor_id=principal.user_id, tenant_id=principal.tenant_id
        )
    )


@router.post(
    "/executions/{execution_id}/resume",
    response_model=ResponseEnvelope[WorkflowExecutionDetailSchema],
)
async def resume_workflow_execution(
    execution_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: Annotated[
        ResumeWorkflowExecutionUseCase, Depends(get_resume_workflow_execution_use_case)
    ],
) -> ResponseEnvelope[WorkflowExecutionDetailSchema]:
    result = await use_case.execute(
        ResumeWorkflowExecutionRequest(
            execution_id=execution_id, actor_id=principal.user_id, tenant_id=principal.tenant_id
        )
    )
    return ResponseEnvelope(data=_to_detail_schema(result), meta=_meta())


@router.get(
    "/executions/{execution_id}/trace",
    response_model=ResponseEnvelope[ExecutionTraceResponseSchema],
)
async def get_execution_trace(
    execution_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: Annotated[GetExecutionTraceUseCase, Depends(get_get_execution_trace_use_case)],
) -> ResponseEnvelope[ExecutionTraceResponseSchema]:
    result = await use_case.execute(
        GetExecutionTraceRequest(
            execution_id=execution_id,
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            can_view_any=_can_view_any(principal),
        )
    )
    return ResponseEnvelope(
        data=ExecutionTraceResponseSchema(
            execution_id=result.execution_id,
            steps=[
                ExecutionTraceStepSchema(
                    node_name=s.node_name,
                    sequence_number=s.sequence_number,
                    status=s.status,
                    latency_ms=s.latency_ms,
                    retry_count=s.retry_count,
                    error_message=s.error_message,
                )
                for s in result.steps
            ],
        ),
        meta=_meta(),
    )
