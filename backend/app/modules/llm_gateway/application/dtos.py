"""Application-layer request/response DTOs."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from app.modules.llm_gateway.domain.enums import ResponseFormat, RoutingStrategy
from app.modules.llm_gateway.domain.value_objects import LLMMessage, ToolDefinition


@dataclass(frozen=True, slots=True)
class GenerateCompletionRequest:
    actor_id: UUID
    tenant_id: UUID | None
    messages: tuple[LLMMessage, ...]
    capability_tag: str = "generation"
    routing_strategy: RoutingStrategy = RoutingStrategy.COST
    manual_model_version_id: UUID | None = None
    temperature: float = 0.7
    max_tokens: int | None = None
    response_format: ResponseFormat = ResponseFormat.TEXT
    tools: tuple[ToolDefinition, ...] = ()
    prompt_version_id: UUID | None = None
    answer_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class CompletionResult:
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


@dataclass(frozen=True, slots=True)
class RequestLogSummary:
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


@dataclass(frozen=True, slots=True)
class ListRequestLogsRequest:
    tenant_id: UUID | None
    limit: int = 20
    cursor: UUID | None = None


@dataclass(frozen=True, slots=True)
class UsageStatsRequest:
    tenant_id: UUID | None
    since_hours: int = 24


@dataclass(frozen=True, slots=True)
class UsageStatsResponse:
    total_requests: int
    cache_hit_count: int
    cache_hit_rate: float
    fallback_count: int
    error_count: int
    total_tokens: int
    total_cost_usd: float
    average_latency_ms: float
