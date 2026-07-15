"""SQLAlchemy repository adapters implementing every workflow
repository port."""

from uuid import UUID

from sqlalchemy import select

from app.domain.enums import ProcessingStatus
from app.infrastructure.db.repository import BaseSQLAlchemyRepository
from app.modules.workflow.domain.entities import WorkflowExecution, WorkflowExecutionStep
from app.modules.workflow.domain.ports.repositories import (
    WorkflowExecutionRepositoryPort,
    WorkflowExecutionStepRepositoryPort,
)
from app.modules.workflow.infrastructure.models import (
    WorkflowExecutionModel,
    WorkflowExecutionStepModel,
)


class WorkflowExecutionRepository(
    BaseSQLAlchemyRepository[WorkflowExecution, WorkflowExecutionModel],
    WorkflowExecutionRepositoryPort,
):
    model_type = WorkflowExecutionModel

    def _to_entity(self, model: WorkflowExecutionModel) -> WorkflowExecution:
        return WorkflowExecution(
            id=model.id,
            tenant_id=model.tenant_id,
            created_by=model.created_by,
            question=model.question,
            conversation_history=list(model.conversation_history),
            status=ProcessingStatus(model.status),
            workflow_version=model.workflow_version,
            state_snapshot=dict(model.state_snapshot),
            completed_nodes=list(model.completed_nodes),
            retry_count=model.retry_count,
            max_retries=model.max_retries,
            error_message=model.error_message,
            cancelled_at=model.cancelled_at,
            completed_at=model.completed_at,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: WorkflowExecution) -> WorkflowExecutionModel:
        return WorkflowExecutionModel(
            id=entity.id,
            tenant_id=entity.tenant_id,
            created_by=entity.created_by,
            question=entity.question,
            conversation_history=list(entity.conversation_history),
            status=entity.status.value,
            workflow_version=entity.workflow_version,
            state_snapshot=dict(entity.state_snapshot),
            completed_nodes=list(entity.completed_nodes),
            retry_count=entity.retry_count,
            max_retries=entity.max_retries,
            error_message=entity.error_message,
            cancelled_at=entity.cancelled_at,
            completed_at=entity.completed_at,
        )

    async def get_by_id_for_tenant(
        self, execution_id: UUID, *, tenant_id: UUID | None
    ) -> WorkflowExecution | None:
        result = await self._session.execute(
            select(WorkflowExecutionModel).where(
                WorkflowExecutionModel.id == execution_id,
                WorkflowExecutionModel.tenant_id == tenant_id,
            )
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def list_for_user(
        self,
        user_id: UUID,
        *,
        tenant_id: UUID | None,
        status: ProcessingStatus | None,
        limit: int,
        cursor: UUID | None,
    ) -> list[WorkflowExecution]:
        stmt = select(WorkflowExecutionModel).where(
            WorkflowExecutionModel.created_by == user_id,
            WorkflowExecutionModel.tenant_id == tenant_id,
        )
        if status is not None:
            stmt = stmt.where(WorkflowExecutionModel.status == status.value)
        if cursor is not None:
            cursor_model = await self._session.get(WorkflowExecutionModel, cursor)
            if cursor_model is not None:
                stmt = stmt.where(WorkflowExecutionModel.created_at < cursor_model.created_at)
        stmt = stmt.order_by(WorkflowExecutionModel.created_at.desc()).limit(limit)
        result = await self._session.execute(stmt)
        return [self._to_entity(model) for model in result.scalars().all()]

    async def save(self, entity: WorkflowExecution) -> None:
        model = await self._session.get(WorkflowExecutionModel, entity.id)
        if model is None:
            return
        model.status = entity.status.value
        model.state_snapshot = dict(entity.state_snapshot)
        model.completed_nodes = list(entity.completed_nodes)
        model.retry_count = entity.retry_count
        model.error_message = entity.error_message
        model.cancelled_at = entity.cancelled_at
        model.completed_at = entity.completed_at
        await self._session.flush()


class WorkflowExecutionStepRepository(
    BaseSQLAlchemyRepository[WorkflowExecutionStep, WorkflowExecutionStepModel],
    WorkflowExecutionStepRepositoryPort,
):
    model_type = WorkflowExecutionStepModel

    def _to_entity(self, model: WorkflowExecutionStepModel) -> WorkflowExecutionStep:
        return WorkflowExecutionStep(
            id=model.id,
            workflow_execution_id=model.workflow_execution_id,
            node_name=model.node_name,
            sequence_number=model.sequence_number,
            status=model.status,
            latency_ms=model.latency_ms,
            retry_count=model.retry_count,
            error_message=model.error_message,
            output_snapshot=dict(model.output_snapshot),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: WorkflowExecutionStep) -> WorkflowExecutionStepModel:
        return WorkflowExecutionStepModel(
            id=entity.id,
            workflow_execution_id=entity.workflow_execution_id,
            node_name=entity.node_name,
            sequence_number=entity.sequence_number,
            status=entity.status,
            latency_ms=entity.latency_ms,
            retry_count=entity.retry_count,
            error_message=entity.error_message,
            output_snapshot=dict(entity.output_snapshot),
        )

    async def list_for_execution(self, workflow_execution_id: UUID) -> list[WorkflowExecutionStep]:
        result = await self._session.execute(
            select(WorkflowExecutionStepModel)
            .where(WorkflowExecutionStepModel.workflow_execution_id == workflow_execution_id)
            .order_by(WorkflowExecutionStepModel.sequence_number.asc())
        )
        return [self._to_entity(model) for model in result.scalars().all()]
