"""SQLAlchemy ORM models for the workflow module's two tables
(`workflow_executions`, `workflow_execution_steps`)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, ForeignKey, Index, func
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.shared.utils.id_utils import generate_entity_id


class WorkflowExecutionModel(Base):
    __tablename__ = "workflow_executions"
    __table_args__ = (
        Index("ix_workflow_executions_created_by_created_at", "created_by", "created_at"),
        Index("ix_workflow_executions_tenant_id", "tenant_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    tenant_id: Mapped[UUID | None] = mapped_column(nullable=True)
    created_by: Mapped[UUID]
    question: Mapped[str]
    conversation_history: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list)
    status: Mapped[str]
    workflow_version: Mapped[int]
    state_snapshot: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    completed_nodes: Mapped[list[str]] = mapped_column(JSON, default=list)
    retry_count: Mapped[int] = mapped_column(default=0)
    max_retries: Mapped[int] = mapped_column(default=3)
    error_message: Mapped[str | None] = mapped_column(nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class WorkflowExecutionStepModel(Base):
    __tablename__ = "workflow_execution_steps"
    __table_args__ = (
        Index(
            "ix_workflow_execution_steps_execution_id_sequence",
            "workflow_execution_id",
            "sequence_number",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    workflow_execution_id: Mapped[UUID] = mapped_column(
        ForeignKey("workflow_executions.id", ondelete="CASCADE")
    )
    node_name: Mapped[str]
    sequence_number: Mapped[int]
    status: Mapped[str]
    latency_ms: Mapped[int]
    retry_count: Mapped[int] = mapped_column(default=0)
    error_message: Mapped[str | None] = mapped_column(nullable=True)
    output_snapshot: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
