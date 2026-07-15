"""Workflow Executor (design explanation's Workflow Executor +
Checkpoint Support + Execution Trace): drives the compiled LangGraph
graph via `astream(..., stream_mode="updates")`, persisting a
`WorkflowExecutionStep` row and a `WorkflowExecution.checkpoint()` after
every completed node — the durable, own-repository-layer alternative to
LangGraph's native `BaseCheckpointSaver` protocol (design explanation's
deliberate architectural choice).
"""

import time
from typing import cast

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.domain.enums import ProcessingStatus
from app.modules.workflow.application.dtos import (
    ExecuteWorkflowRequest,
    WorkflowExecutionDetail,
)
from app.modules.workflow.application.mapping import to_execution_summary
from app.modules.workflow.domain.constants import NODE_ORDER
from app.modules.workflow.domain.entities import WorkflowExecution, WorkflowExecutionStep
from app.modules.workflow.domain.enums import AuditAction, StepStatus
from app.modules.workflow.domain.state import WorkflowState
from app.modules.workflow.infrastructure.graph_builder import CompiledWorkflowGraph
from app.modules.workflow.infrastructure.metrics import WORKFLOW_EXECUTIONS_TOTAL
from app.modules.workflow.infrastructure.unit_of_work import WorkflowUnitOfWork

_NODE_SEQUENCE: dict[str, int] = {name.value: index for index, name in enumerate(NODE_ORDER)}


class ExecuteWorkflowUseCase(UseCase[ExecuteWorkflowRequest, WorkflowExecutionDetail]):
    def __init__(self, uow: WorkflowUnitOfWork, compiled_graph: CompiledWorkflowGraph) -> None:
        self._uow = uow
        self._compiled_graph = compiled_graph

    async def execute(self, request: ExecuteWorkflowRequest) -> WorkflowExecutionDetail:
        execution = WorkflowExecution(
            tenant_id=request.tenant_id,
            created_by=request.actor_id,
            question=request.question,
            conversation_history=list(request.conversation_history),
        )
        async with self._uow:
            execution.start_processing()
            await self._uow.workflow_executions.add(execution)
            await self._uow.commit()

        seed_state: dict[str, object] = {
            "question": request.question,
            "conversation_history": list(request.conversation_history),
            "tenant_id": str(request.tenant_id) if request.tenant_id else None,
            "actor_id": str(request.actor_id),
            "completed_nodes": [],
            "errors": [],
        }
        return await self.run(execution, seed_state)

    async def run(
        self, execution: WorkflowExecution, seed_state: dict[str, object]
    ) -> WorkflowExecutionDetail:
        """Drives `execution` through the compiled graph starting from
        `seed_state` — shared by `execute()` (a fresh, blank seed) and
        `ResumeWorkflowExecutionUseCase` (seeded from the last persisted
        `state_snapshot`, this milestone's Resume Support)."""

        accumulated_state = dict(seed_state)
        last_yield_at = time.monotonic()
        try:
            async for update in self._compiled_graph.astream(
                cast("WorkflowState", accumulated_state),
                config={"configurable": {"thread_id": str(execution.id)}},
                stream_mode="updates",
            ):
                now = time.monotonic()
                latency_ms = int((now - last_yield_at) * 1000)
                last_yield_at = now
                for node_name, partial_update in update.items():
                    accumulated_state.update(partial_update)
                    await self._record_step(execution, node_name, partial_update, latency_ms)
        except Exception as exc:  # noqa: BLE001
            async with self._uow:
                execution.checkpoint(
                    state_snapshot=accumulated_state,
                    completed_nodes=cast("list[str]", accumulated_state.get("completed_nodes", [])),
                )
                exhausted = execution.record_failure(str(exc))
                await self._uow.workflow_executions.save(execution)
                if exhausted:
                    WORKFLOW_EXECUTIONS_TOTAL.labels(status=ProcessingStatus.FAILED.value).inc()
                await self._uow.commit()
            raise

        metadata = cast("dict[str, object]", accumulated_state.get("metadata") or {})
        degraded = bool(accumulated_state.get("errors")) or metadata.get("status") == "degraded"

        async with self._uow:
            execution.checkpoint(
                state_snapshot=accumulated_state,
                completed_nodes=cast("list[str]", accumulated_state.get("completed_nodes", [])),
            )
            execution.complete(degraded=degraded)
            await self._uow.workflow_executions.save(execution)
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=execution.tenant_id,
                    actor_id=execution.created_by,
                    action=AuditAction.WORKFLOW_EXECUTED.value,
                    target_type="workflow_execution",
                    target_id=execution.id,
                )
            )
            await self._uow.commit()

        WORKFLOW_EXECUTIONS_TOTAL.labels(status=execution.status.value).inc()

        return WorkflowExecutionDetail(
            execution=to_execution_summary(execution),
            metadata=metadata,
            citations=cast("list[dict[str, object]]", accumulated_state.get("citations", [])),
            diagram_requests=cast(
                "list[dict[str, object]]", accumulated_state.get("diagram_requests", [])
            ),
            confidence=float(cast("float", accumulated_state.get("confidence", 0.0))),
            errors=cast("list[dict[str, object]]", accumulated_state.get("errors", [])),
        )

    async def _record_step(
        self,
        execution: WorkflowExecution,
        node_name: str,
        partial_update: dict[str, object],
        latency_ms: int,
    ) -> None:
        errors = cast("list[dict[str, object]]", partial_update.get("errors") or [])
        failed = any(error.get("node") == node_name for error in errors)
        step = WorkflowExecutionStep(
            workflow_execution_id=execution.id,
            node_name=node_name,
            sequence_number=_NODE_SEQUENCE.get(node_name, len(_NODE_SEQUENCE)),
            status=StepStatus.FAILED.value if failed else StepStatus.COMPLETED.value,
            latency_ms=latency_ms,
            output_snapshot=partial_update,
        )
        async with self._uow:
            await self._uow.workflow_execution_steps.add(step)
            await self._uow.commit()
