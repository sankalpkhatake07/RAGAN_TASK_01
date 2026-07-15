"""In-memory fakes for workflow application-layer unit tests — mirrors
`tests.unit.modules.retrieval.application.fakes`'s established pattern
(`WorkflowUnitOfWork` is a concrete class, not a port, the same
documented DIP gap every prior module's fakes note; test files are
excluded from `mypy --strict`, `pyproject.toml`).
"""

from datetime import datetime
from types import TracebackType
from uuid import UUID

from app.domain.audit_log_entry import AuditLogEntry
from app.domain.enums import ProcessingStatus
from app.modules.workflow.domain.entities import WorkflowExecution, WorkflowExecutionStep


class FakeWorkflowExecutionRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, WorkflowExecution] = {}

    async def get_by_id(self, entity_id: UUID) -> WorkflowExecution | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: WorkflowExecution) -> WorkflowExecution:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_id_for_tenant(
        self, execution_id: UUID, *, tenant_id: UUID | None
    ) -> WorkflowExecution | None:
        execution = self.by_id.get(execution_id)
        return execution if execution is not None and execution.tenant_id == tenant_id else None

    async def list_for_user(
        self,
        user_id: UUID,
        *,
        tenant_id: UUID | None,
        status: ProcessingStatus | None,
        limit: int,
        cursor: UUID | None,  # noqa: ARG002
    ) -> list[WorkflowExecution]:
        results = [
            e for e in self.by_id.values() if e.created_by == user_id and e.tenant_id == tenant_id
        ]
        if status is not None:
            results = [e for e in results if e.status == status]
        results.sort(key=lambda e: e.created_at, reverse=True)
        return results[:limit]

    async def save(self, entity: WorkflowExecution) -> None:
        self.by_id[entity.id] = entity


class FakeWorkflowExecutionStepRepository:
    def __init__(self) -> None:
        self.steps: list[WorkflowExecutionStep] = []

    async def get_by_id(self, entity_id: UUID) -> WorkflowExecutionStep | None:
        return next((s for s in self.steps if s.id == entity_id), None)

    async def add(self, entity: WorkflowExecutionStep) -> WorkflowExecutionStep:
        self.steps.append(entity)
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.steps = [s for s in self.steps if s.id != entity_id]

    async def list_for_execution(self, workflow_execution_id: UUID) -> list[WorkflowExecutionStep]:
        return sorted(
            (s for s in self.steps if s.workflow_execution_id == workflow_execution_id),
            key=lambda s: s.sequence_number,
        )


class FakeAuditLogRepository:
    def __init__(self) -> None:
        self.entries: list[AuditLogEntry] = []

    async def get_by_id(self, entity_id: UUID) -> AuditLogEntry | None:
        return next((e for e in self.entries if e.id == entity_id), None)

    async def add(self, entity: AuditLogEntry) -> AuditLogEntry:
        self.entries.append(entity)
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.entries = [e for e in self.entries if e.id != entity_id]

    async def list_for_actor(self, actor_id: UUID, *, since: datetime | None = None) -> list:
        return [e for e in self.entries if e.actor_id == actor_id]


class FakeWorkflowUnitOfWork:
    def __init__(self) -> None:
        self.workflow_executions = FakeWorkflowExecutionRepository()
        self.workflow_execution_steps = FakeWorkflowExecutionStepRepository()
        self.audit_logs = FakeAuditLogRepository()
        self.committed = False

    async def __aenter__(self) -> "FakeWorkflowUnitOfWork":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    async def commit(self) -> None:
        self.committed = True

    async def rollback(self) -> None:
        pass
