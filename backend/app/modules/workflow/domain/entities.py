"""Workflow domain entities.

Plain dataclasses extending `app.domain.base_entity.AggregateRoot`
(CODING_STANDARDS.md §11), matching every prior module's convention.
`WorkflowExecution.status` reuses the foundation `ProcessingStatus`
enum, the same as OCR/chunking/embedding.
"""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from app.domain.base_entity import AggregateRoot
from app.domain.enums import ProcessingStatus
from app.modules.workflow.domain.constants import WORKFLOW_VERSION
from app.shared.utils.datetime_utils import utc_now


@dataclass(kw_only=True)
class WorkflowExecution(AggregateRoot):
    """One run of the LangGraph orchestration graph over a single
    question."""

    tenant_id: UUID | None = None
    created_by: UUID
    question: str
    conversation_history: list[dict[str, str]] = field(default_factory=list)
    status: ProcessingStatus = ProcessingStatus.QUEUED
    workflow_version: int = WORKFLOW_VERSION
    state_snapshot: dict[str, object] = field(default_factory=dict)
    """The latest persisted `WorkflowState` — Checkpoint Support (design
    explanation §2): durable at our own repository layer, not LangGraph's
    native `BaseCheckpointSaver` protocol (a deliberate, documented
    choice — see the module README)."""

    completed_nodes: list[str] = field(default_factory=list)
    retry_count: int = 0
    max_retries: int = 3
    error_message: str | None = None
    cancelled_at: datetime | None = None
    completed_at: datetime | None = None

    @property
    def is_cancelled(self) -> bool:
        return self.cancelled_at is not None

    @property
    def is_terminal(self) -> bool:
        return self.status in (
            ProcessingStatus.COMPLETED,
            ProcessingStatus.DEGRADED,
            ProcessingStatus.FAILED,
        )

    def cancel(self) -> None:
        if self.is_terminal:
            raise ValueError(f"Cannot cancel a job already in terminal status {self.status!r}")
        self.cancelled_at = utc_now()
        self.touch()

    def start_processing(self) -> None:
        if self.status != ProcessingStatus.QUEUED:
            raise ValueError(f"Cannot start processing from status {self.status!r}")
        if self.is_cancelled:
            raise ValueError("Cannot start processing a cancelled execution")
        self.status = ProcessingStatus.PROCESSING
        self.touch()

    def checkpoint(self, *, state_snapshot: dict[str, object], completed_nodes: list[str]) -> None:
        """Persist progress after a node completes — the durability half
        of Checkpoint/Resume Support."""

        self.state_snapshot = state_snapshot
        self.completed_nodes = completed_nodes
        self.touch()

    def complete(self, *, degraded: bool) -> None:
        self.status = ProcessingStatus.DEGRADED if degraded else ProcessingStatus.COMPLETED
        self.completed_at = utc_now()
        self.touch()

    def record_failure(self, error_message: str) -> bool:
        """Record a node-exhausted-retries failure. Returns `True` if
        retries are now exhausted (execution is terminally `FAILED`),
        `False` if reset to `QUEUED` for another attempt."""

        self.retry_count += 1
        self.error_message = error_message
        self.touch()
        if self.retry_count >= self.max_retries:
            self.status = ProcessingStatus.FAILED
            self.completed_at = utc_now()
            return True
        self.status = ProcessingStatus.QUEUED
        return False

    def resume(self) -> None:
        if self.status not in (ProcessingStatus.FAILED, ProcessingStatus.DEGRADED):
            raise ValueError(f"Cannot resume an execution in status {self.status!r}")
        self.status = ProcessingStatus.QUEUED
        self.error_message = None
        self.touch()


@dataclass(kw_only=True)
class WorkflowExecutionStep(AggregateRoot):
    """One node's outcome within a `WorkflowExecution` — the Execution
    Trace (design explanation's Implement list)."""

    workflow_execution_id: UUID
    node_name: str
    sequence_number: int
    status: str
    latency_ms: int
    retry_count: int = 0
    error_message: str | None = None
    output_snapshot: dict[str, object] = field(default_factory=dict)
