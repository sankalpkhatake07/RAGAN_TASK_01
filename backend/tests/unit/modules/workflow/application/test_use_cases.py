"""Unit tests for every workflow application-layer use case, backed by
the in-memory `FakeWorkflowUnitOfWork` (mirrors
`tests.unit.modules.retrieval.application.fakes`'s fake pattern).
`ExecuteWorkflowUseCase`/`ResumeWorkflowExecutionUseCase` are exercised
against a small *real* compiled LangGraph graph built from fake node
dependencies rather than a mocked graph — more valuable coverage of the
actual executor/checkpoint/trace wiring.
"""

from uuid import uuid4

import pytest

from app.domain.enums import ProcessingStatus
from app.infrastructure.resilience.circuit_breaker import CircuitBreaker
from app.modules.ai_platform.application.dtos import ResolveActiveModelRequest, ResolvedModel
from app.modules.retrieval.application.dtos import (
    ContextBlockResult,
    RetrieveContextRequest,
    RetrieveContextResponse,
)
from app.modules.workflow.application.dtos import (
    CancelWorkflowExecutionRequest,
    ExecuteWorkflowRequest,
    GetExecutionTraceRequest,
    GetWorkflowExecutionRequest,
    ListWorkflowExecutionsRequest,
    ResumeWorkflowExecutionRequest,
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
from app.modules.workflow.domain.entities import WorkflowExecution
from app.modules.workflow.domain.exceptions import (
    WorkflowExecutionNotCancellableError,
    WorkflowExecutionNotFoundError,
    WorkflowExecutionNotResumableError,
)
from app.modules.workflow.infrastructure.graph_builder import WorkflowGraphBuilder
from app.modules.workflow.infrastructure.node_registry import NodeDependencies
from tests.unit.modules.workflow.application.fakes import FakeWorkflowUnitOfWork


async def _fake_retrieve_context(request: RetrieveContextRequest) -> RetrieveContextResponse:
    return RetrieveContextResponse(
        search_query_id=uuid4(),
        blocks=[
            ContextBlockResult(
                content="Gravity is a force of attraction between masses.",
                chunk_ids=[uuid4()],
                score=0.9,
                chunk_type="paragraph",
                chapter="Ch1",
                section="1.1",
            )
        ],
        confidence_score=0.9,
        total_estimated_tokens=50,
        cache_hit=False,
        latency_ms=5,
    )


async def _fake_resolve_active_model(request: ResolveActiveModelRequest) -> ResolvedModel:
    return ResolvedModel(
        model_id=uuid4(),
        model_version_id=uuid4(),
        name="gpt-4o",
        provider="openai",
        version_label="v1",
        cost_per_1k_tokens="0.005",  # type: ignore[arg-type]
    )


def _compiled_graph(*, retrieve_context=_fake_retrieve_context):  # noqa: ANN001, ANN201
    builder = WorkflowGraphBuilder(
        circuit_breaker=CircuitBreaker(failure_threshold=100, cooldown_seconds=60),
        max_retries=1,
        timeout_seconds=5.0,
    )
    return builder.build(
        NodeDependencies(
            retrieve_context=retrieve_context,
            resolve_active_model=_fake_resolve_active_model,
        )
    )


# --- ExecuteWorkflowUseCase ------------------------------------------------


async def test_execute_workflow_use_case_completes_and_persists_steps() -> None:
    uow = FakeWorkflowUnitOfWork()
    use_case = ExecuteWorkflowUseCase(uow, _compiled_graph())
    actor_id = uuid4()

    result = await use_case.execute(
        ExecuteWorkflowRequest(actor_id=actor_id, tenant_id=None, question="What is gravity?")
    )

    assert result.execution.status == "completed"
    assert result.metadata["status"] == "completed"
    assert len(result.citations) == 1
    assert uow.committed is True

    stored = list(uow.workflow_executions.by_id.values())
    assert len(stored) == 1
    assert stored[0].status == ProcessingStatus.COMPLETED

    steps = await uow.workflow_execution_steps.list_for_execution(stored[0].id)
    assert len(steps) == 13
    assert steps[0].node_name == "question_received"

    assert len(uow.audit_logs.entries) == 1
    assert uow.audit_logs.entries[0].action == "workflow.executed"


async def test_execute_workflow_use_case_degrades_on_retrieval_failure() -> None:
    async def failing_retrieve_context(request: RetrieveContextRequest) -> RetrieveContextResponse:
        raise RuntimeError("qdrant unreachable")

    uow = FakeWorkflowUnitOfWork()
    use_case = ExecuteWorkflowUseCase(
        uow, _compiled_graph(retrieve_context=failing_retrieve_context)
    )

    result = await use_case.execute(
        ExecuteWorkflowRequest(actor_id=uuid4(), tenant_id=None, question="What is gravity?")
    )

    assert result.execution.status == "degraded"
    assert len(result.errors) == 1
    assert result.errors[0]["node"] == "hybrid_retrieval"


# --- GetWorkflowExecutionUseCase --------------------------------------------


async def test_get_workflow_execution_returns_detail_for_the_owner() -> None:
    uow = FakeWorkflowUnitOfWork()
    owner = uuid4()
    execution = WorkflowExecution(created_by=owner, question="q")
    execution.state_snapshot = {
        "metadata": {"status": "completed"},
        "citations": [],
        "confidence": 0.5,
    }
    await uow.workflow_executions.add(execution)

    use_case = GetWorkflowExecutionUseCase(uow)
    result = await use_case.execute(
        GetWorkflowExecutionRequest(
            execution_id=execution.id, actor_id=owner, tenant_id=None, can_view_any=False
        )
    )

    assert result.execution.id == execution.id
    assert result.confidence == 0.5


async def test_get_workflow_execution_not_found_raises() -> None:
    uow = FakeWorkflowUnitOfWork()
    use_case = GetWorkflowExecutionUseCase(uow)

    with pytest.raises(WorkflowExecutionNotFoundError):
        await use_case.execute(
            GetWorkflowExecutionRequest(
                execution_id=uuid4(), actor_id=uuid4(), tenant_id=None, can_view_any=False
            )
        )


async def test_get_workflow_execution_rejects_a_different_owner_without_view_any() -> None:
    uow = FakeWorkflowUnitOfWork()
    execution = WorkflowExecution(created_by=uuid4(), question="q")
    await uow.workflow_executions.add(execution)

    use_case = GetWorkflowExecutionUseCase(uow)
    with pytest.raises(WorkflowExecutionNotFoundError):
        await use_case.execute(
            GetWorkflowExecutionRequest(
                execution_id=execution.id, actor_id=uuid4(), tenant_id=None, can_view_any=False
            )
        )


async def test_get_workflow_execution_allows_a_different_owner_with_view_any() -> None:
    uow = FakeWorkflowUnitOfWork()
    execution = WorkflowExecution(created_by=uuid4(), question="q")
    await uow.workflow_executions.add(execution)

    use_case = GetWorkflowExecutionUseCase(uow)
    result = await use_case.execute(
        GetWorkflowExecutionRequest(
            execution_id=execution.id, actor_id=uuid4(), tenant_id=None, can_view_any=True
        )
    )

    assert result.execution.id == execution.id


# --- ListWorkflowExecutionsUseCase ------------------------------------------


async def test_list_workflow_executions_filters_by_owner_and_status() -> None:
    uow = FakeWorkflowUnitOfWork()
    owner = uuid4()
    completed = WorkflowExecution(created_by=owner, question="q1")
    completed.status = ProcessingStatus.COMPLETED
    queued = WorkflowExecution(created_by=owner, question="q2")
    other_users = WorkflowExecution(created_by=uuid4(), question="q3")
    for execution in (completed, queued, other_users):
        await uow.workflow_executions.add(execution)

    use_case = ListWorkflowExecutionsUseCase(uow)
    result = await use_case.execute(
        ListWorkflowExecutionsRequest(
            actor_id=owner, tenant_id=None, can_view_any=False, status="completed"
        )
    )

    assert len(result) == 1
    assert result[0].id == completed.id


# --- CancelWorkflowExecutionUseCase -----------------------------------------


async def test_cancel_workflow_execution_marks_cancelled_and_audits() -> None:
    uow = FakeWorkflowUnitOfWork()
    owner = uuid4()
    execution = WorkflowExecution(created_by=owner, question="q")
    await uow.workflow_executions.add(execution)

    use_case = CancelWorkflowExecutionUseCase(uow)
    await use_case.execute(
        CancelWorkflowExecutionRequest(execution_id=execution.id, actor_id=owner, tenant_id=None)
    )

    stored = uow.workflow_executions.by_id[execution.id]
    assert stored.is_cancelled is True
    assert uow.audit_logs.entries[0].action == "workflow.cancelled"


async def test_cancel_workflow_execution_not_found_raises() -> None:
    uow = FakeWorkflowUnitOfWork()
    use_case = CancelWorkflowExecutionUseCase(uow)

    with pytest.raises(WorkflowExecutionNotFoundError):
        await use_case.execute(
            CancelWorkflowExecutionRequest(execution_id=uuid4(), actor_id=uuid4(), tenant_id=None)
        )


async def test_cancel_workflow_execution_rejects_someone_elses_execution() -> None:
    uow = FakeWorkflowUnitOfWork()
    execution = WorkflowExecution(created_by=uuid4(), question="q")
    await uow.workflow_executions.add(execution)

    use_case = CancelWorkflowExecutionUseCase(uow)
    with pytest.raises(WorkflowExecutionNotFoundError):
        await use_case.execute(
            CancelWorkflowExecutionRequest(
                execution_id=execution.id, actor_id=uuid4(), tenant_id=None
            )
        )


async def test_cancel_workflow_execution_already_terminal_raises_not_cancellable() -> None:
    uow = FakeWorkflowUnitOfWork()
    owner = uuid4()
    execution = WorkflowExecution(created_by=owner, question="q")
    execution.start_processing()
    execution.complete(degraded=False)
    await uow.workflow_executions.add(execution)

    use_case = CancelWorkflowExecutionUseCase(uow)
    with pytest.raises(WorkflowExecutionNotCancellableError):
        await use_case.execute(
            CancelWorkflowExecutionRequest(
                execution_id=execution.id, actor_id=owner, tenant_id=None
            )
        )


# --- ResumeWorkflowExecutionUseCase -----------------------------------------


async def test_resume_workflow_execution_reruns_the_graph_from_failed() -> None:
    uow = FakeWorkflowUnitOfWork()
    owner = uuid4()
    execution = WorkflowExecution(created_by=owner, question="What is gravity?", max_retries=1)
    execution.start_processing()
    execution.record_failure("boom")  # max_retries=1 -> retries exhausted -> FAILED
    assert execution.status == ProcessingStatus.FAILED
    await uow.workflow_executions.add(execution)

    executor = ExecuteWorkflowUseCase(uow, _compiled_graph())
    use_case = ResumeWorkflowExecutionUseCase(uow, executor)

    result = await use_case.execute(
        ResumeWorkflowExecutionRequest(execution_id=execution.id, actor_id=owner, tenant_id=None)
    )

    assert result.execution.status == "completed"
    assert uow.audit_logs.entries[0].action == "workflow.resumed"


async def test_resume_workflow_execution_not_found_raises() -> None:
    uow = FakeWorkflowUnitOfWork()
    executor = ExecuteWorkflowUseCase(uow, _compiled_graph())
    use_case = ResumeWorkflowExecutionUseCase(uow, executor)

    with pytest.raises(WorkflowExecutionNotFoundError):
        await use_case.execute(
            ResumeWorkflowExecutionRequest(execution_id=uuid4(), actor_id=uuid4(), tenant_id=None)
        )


async def test_resume_workflow_execution_not_resumable_when_not_terminal() -> None:
    uow = FakeWorkflowUnitOfWork()
    owner = uuid4()
    execution = WorkflowExecution(created_by=owner, question="q")
    await uow.workflow_executions.add(execution)  # still QUEUED

    executor = ExecuteWorkflowUseCase(uow, _compiled_graph())
    use_case = ResumeWorkflowExecutionUseCase(uow, executor)

    with pytest.raises(WorkflowExecutionNotResumableError):
        await use_case.execute(
            ResumeWorkflowExecutionRequest(
                execution_id=execution.id, actor_id=owner, tenant_id=None
            )
        )


# --- GetExecutionTraceUseCase -----------------------------------------------


async def test_get_execution_trace_returns_ordered_steps() -> None:
    uow = FakeWorkflowUnitOfWork()
    owner = uuid4()
    execution = WorkflowExecution(created_by=owner, question="q")
    await uow.workflow_executions.add(execution)

    from app.modules.workflow.domain.entities import WorkflowExecutionStep

    await uow.workflow_execution_steps.add(
        WorkflowExecutionStep(
            workflow_execution_id=execution.id,
            node_name="query_expansion",
            sequence_number=2,
            status="completed",
            latency_ms=5,
        )
    )
    await uow.workflow_execution_steps.add(
        WorkflowExecutionStep(
            workflow_execution_id=execution.id,
            node_name="question_received",
            sequence_number=0,
            status="completed",
            latency_ms=3,
        )
    )

    use_case = GetExecutionTraceUseCase(uow)
    result = await use_case.execute(
        GetExecutionTraceRequest(
            execution_id=execution.id, actor_id=owner, tenant_id=None, can_view_any=False
        )
    )

    assert [step.node_name for step in result.steps] == ["question_received", "query_expansion"]


async def test_get_execution_trace_not_found_raises() -> None:
    uow = FakeWorkflowUnitOfWork()
    use_case = GetExecutionTraceUseCase(uow)

    with pytest.raises(WorkflowExecutionNotFoundError):
        await use_case.execute(
            GetExecutionTraceRequest(
                execution_id=uuid4(), actor_id=uuid4(), tenant_id=None, can_view_any=False
            )
        )
