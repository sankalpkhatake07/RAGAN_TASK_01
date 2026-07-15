"""Repository ports for the workflow aggregates."""

from abc import abstractmethod
from uuid import UUID

from app.domain.enums import ProcessingStatus
from app.domain.ports.repository import RepositoryPort
from app.modules.workflow.domain.entities import WorkflowExecution, WorkflowExecutionStep


class WorkflowExecutionRepositoryPort(RepositoryPort[WorkflowExecution]):
    @abstractmethod
    async def get_by_id_for_tenant(
        self, execution_id: UUID, *, tenant_id: UUID | None
    ) -> WorkflowExecution | None: ...

    @abstractmethod
    async def list_for_user(
        self,
        user_id: UUID,
        *,
        tenant_id: UUID | None,
        status: ProcessingStatus | None,
        limit: int,
        cursor: UUID | None,
    ) -> list[WorkflowExecution]: ...

    @abstractmethod
    async def save(self, entity: WorkflowExecution) -> None:
        """Persist mutations to an already-tracked execution."""


class WorkflowExecutionStepRepositoryPort(RepositoryPort[WorkflowExecutionStep]):
    @abstractmethod
    async def list_for_execution(self, workflow_execution_id: UUID) -> list[WorkflowExecutionStep]:
        """Every step for an execution, ordered by `sequence_number` —
        the Execution Trace."""
