"""LLM Gateway domain entities."""

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from app.domain.base_entity import AggregateRoot
from app.modules.llm_gateway.domain.enums import RequestStatus


@dataclass(kw_only=True)
class LLMRequestLog(AggregateRoot):
    """One record of a single logical generation call — the Cost
    Tracking + Token Accounting + Latency Tracking record (design
    explanation §5/§6), written once per `generate`/`stream` call
    regardless of how many fallback attempts it took internally.

    `answer_id` stays nullable and FK-less (the `answers` table doesn't
    exist yet) — the same forward-compatible-placeholder pattern
    `ocr_jobs.question_id` already established.
    """

    tenant_id: UUID | None = None
    actor_id: UUID | None = None
    provider: str
    model: str
    model_version_id: UUID | None = None
    prompt_version_id: UUID | None = None
    answer_id: UUID | None = None
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    tokens_estimated: bool = False
    cost_usd: Decimal
    latency_ms: int
    status: RequestStatus
    cache_hit: bool = False
    fallback_count: int = 0
    error_message: str | None = None
