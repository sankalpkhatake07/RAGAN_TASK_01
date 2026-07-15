"""In-memory fakes for llm_gateway application-layer unit tests —
mirrors `tests.unit.modules.workflow.application.fakes`'s established
pattern."""

from datetime import datetime
from types import TracebackType
from uuid import UUID

from app.domain.audit_log_entry import AuditLogEntry
from app.modules.llm_gateway.domain.entities import LLMRequestLog
from app.modules.llm_gateway.domain.ports.repositories import LLMUsageStats


class FakeLLMRequestLogRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, LLMRequestLog] = {}

    async def get_by_id(self, entity_id: UUID) -> LLMRequestLog | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: LLMRequestLog) -> LLMRequestLog:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def list_for_tenant(
        self,
        *,
        tenant_id: UUID | None,
        limit: int,
        cursor: UUID | None,  # noqa: ARG002
    ) -> list[LLMRequestLog]:
        results = [log for log in self.by_id.values() if log.tenant_id == tenant_id]
        results.sort(key=lambda log: log.created_at, reverse=True)
        return results[:limit]

    async def stats_since(self, since: datetime, *, tenant_id: UUID | None) -> LLMUsageStats:
        logs = [
            log
            for log in self.by_id.values()
            if log.created_at >= since and (tenant_id is None or log.tenant_id == tenant_id)
        ]
        total = len(logs)
        return LLMUsageStats(
            total_requests=total,
            cache_hit_count=sum(1 for log in logs if log.cache_hit),
            fallback_count=sum(log.fallback_count for log in logs),
            error_count=sum(1 for log in logs if log.status.value == "error"),
            total_tokens=sum(log.total_tokens for log in logs),
            total_cost_usd=float(sum(log.cost_usd for log in logs)),
            average_latency_ms=(sum(log.latency_ms for log in logs) / total) if total else 0.0,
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


class FakeLLMGatewayUnitOfWork:
    def __init__(self) -> None:
        self.request_logs = FakeLLMRequestLogRepository()
        self.audit_logs = FakeAuditLogRepository()
        self.committed = False

    async def __aenter__(self) -> "FakeLLMGatewayUnitOfWork":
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
