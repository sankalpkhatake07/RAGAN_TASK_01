"""Repository port for the `LLMRequestLog` aggregate."""

from abc import abstractmethod
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.domain.ports.repository import RepositoryPort
from app.modules.llm_gateway.domain.entities import LLMRequestLog


@dataclass(frozen=True, slots=True)
class LLMUsageStats:
    total_requests: int
    cache_hit_count: int
    fallback_count: int
    error_count: int
    total_tokens: int
    total_cost_usd: float
    average_latency_ms: float


class LLMRequestLogRepositoryPort(RepositoryPort[LLMRequestLog]):
    @abstractmethod
    async def list_for_tenant(
        self,
        *,
        tenant_id: UUID | None,
        limit: int,
        cursor: UUID | None,
    ) -> list[LLMRequestLog]: ...

    @abstractmethod
    async def stats_since(self, since: datetime, *, tenant_id: UUID | None) -> LLMUsageStats: ...
