"""Pydantic request/response DTOs for the LLM Gateway API."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.modules.llm_gateway.domain.enums import MessageRole, ResponseFormat, RoutingStrategy


class MessageSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: MessageRole
    content: str


class ToolDefinitionSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    description: str
    parameters: dict[str, object] = {}


class GenerateCompletionRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    messages: list[MessageSchema]
    capability_tag: str = "generation"
    routing_strategy: RoutingStrategy = RoutingStrategy.COST
    manual_model_version_id: UUID | None = None
    temperature: float = 0.7
    max_tokens: int | None = None
    response_format: ResponseFormat = ResponseFormat.TEXT
    tools: list[ToolDefinitionSchema] = []
    prompt_version_id: UUID | None = None


class CompletionResultSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_log_id: UUID
    provider: str
    model: str
    model_version_id: UUID
    content: str
    finish_reason: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: Decimal
    latency_ms: int
    cache_hit: bool
    fallback_count: int


class RequestLogSummarySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    provider: str
    model: str
    status: str
    total_tokens: int
    cost_usd: Decimal
    latency_ms: int
    cache_hit: bool
    fallback_count: int
    created_at: datetime


class UsageStatsResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_requests: int
    cache_hit_count: int
    cache_hit_rate: float
    fallback_count: int
    error_count: int
    total_tokens: int
    total_cost_usd: float
    average_latency_ms: float
