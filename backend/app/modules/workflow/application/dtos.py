"""Application-layer request/response DTOs.

Plain dataclasses (CODING_STANDARDS.md §11) — Pydantic API schemas map to
and from these at the API boundary, never the other way around.
"""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ExecuteWorkflowRequest:
    actor_id: UUID
    tenant_id: UUID | None
    question: str
    conversation_history: list[dict[str, str]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class WorkflowExecutionSummary:
    id: UUID
    status: str
    question: str
    workflow_version: int
    retry_count: int
    completed_nodes: list[str]
    is_cancelled: bool
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


@dataclass(frozen=True, slots=True)
class WorkflowExecutionDetail:
    execution: WorkflowExecutionSummary
    metadata: dict[str, object]
    citations: list[dict[str, object]]
    diagram_requests: list[dict[str, object]]
    confidence: float
    errors: list[dict[str, object]]


@dataclass(frozen=True, slots=True)
class ListWorkflowExecutionsRequest:
    actor_id: UUID
    tenant_id: UUID | None
    can_view_any: bool
    status: str | None = None
    limit: int = 20
    cursor: UUID | None = None


@dataclass(frozen=True, slots=True)
class GetWorkflowExecutionRequest:
    execution_id: UUID
    actor_id: UUID
    tenant_id: UUID | None
    can_view_any: bool


@dataclass(frozen=True, slots=True)
class CancelWorkflowExecutionRequest:
    execution_id: UUID
    actor_id: UUID
    tenant_id: UUID | None


@dataclass(frozen=True, slots=True)
class ResumeWorkflowExecutionRequest:
    execution_id: UUID
    actor_id: UUID
    tenant_id: UUID | None


@dataclass(frozen=True, slots=True)
class ExecutionTraceStep:
    node_name: str
    sequence_number: int
    status: str
    latency_ms: int
    retry_count: int
    error_message: str | None


@dataclass(frozen=True, slots=True)
class GetExecutionTraceRequest:
    execution_id: UUID
    actor_id: UUID
    tenant_id: UUID | None
    can_view_any: bool


@dataclass(frozen=True, slots=True)
class ExecutionTraceResponse:
    execution_id: UUID
    steps: list[ExecutionTraceStep]
