"""Pydantic response/request DTOs for the workflow API."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ConversationTurnSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: str
    content: str


class ExecuteWorkflowRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str
    conversation_history: list[ConversationTurnSchema] = []


class WorkflowExecutionSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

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


class WorkflowExecutionDetailSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution: WorkflowExecutionSchema
    metadata: dict[str, object]
    citations: list[dict[str, object]]
    diagram_requests: list[dict[str, object]]
    confidence: float
    errors: list[dict[str, object]]


class ExecutionTraceStepSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_name: str
    sequence_number: int
    status: str
    latency_ms: int
    retry_count: int
    error_message: str | None


class ExecutionTraceResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_id: UUID
    steps: list[ExecutionTraceStepSchema]
