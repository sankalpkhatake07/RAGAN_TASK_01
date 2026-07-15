"""SQLAlchemy repository adapter implementing `LLMRequestLogRepositoryPort`."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Integer, func, select

from app.infrastructure.db.repository import BaseSQLAlchemyRepository
from app.modules.llm_gateway.domain.entities import LLMRequestLog
from app.modules.llm_gateway.domain.enums import RequestStatus
from app.modules.llm_gateway.domain.ports.repositories import (
    LLMRequestLogRepositoryPort,
    LLMUsageStats,
)
from app.modules.llm_gateway.infrastructure.models import LLMRequestLogModel


class LLMRequestLogRepository(
    BaseSQLAlchemyRepository[LLMRequestLog, LLMRequestLogModel], LLMRequestLogRepositoryPort
):
    model_type = LLMRequestLogModel

    def _to_entity(self, model: LLMRequestLogModel) -> LLMRequestLog:
        return LLMRequestLog(
            id=model.id,
            tenant_id=model.tenant_id,
            actor_id=model.actor_id,
            provider=model.provider,
            model=model.model,
            model_version_id=model.model_version_id,
            prompt_version_id=model.prompt_version_id,
            answer_id=model.answer_id,
            prompt_tokens=model.prompt_tokens,
            completion_tokens=model.completion_tokens,
            total_tokens=model.total_tokens,
            tokens_estimated=model.tokens_estimated,
            cost_usd=model.cost_usd,
            latency_ms=model.latency_ms,
            status=RequestStatus(model.status),
            cache_hit=model.cache_hit,
            fallback_count=model.fallback_count,
            error_message=model.error_message,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: LLMRequestLog) -> LLMRequestLogModel:
        return LLMRequestLogModel(
            id=entity.id,
            tenant_id=entity.tenant_id,
            actor_id=entity.actor_id,
            provider=entity.provider,
            model=entity.model,
            model_version_id=entity.model_version_id,
            prompt_version_id=entity.prompt_version_id,
            answer_id=entity.answer_id,
            prompt_tokens=entity.prompt_tokens,
            completion_tokens=entity.completion_tokens,
            total_tokens=entity.total_tokens,
            tokens_estimated=entity.tokens_estimated,
            cost_usd=entity.cost_usd,
            latency_ms=entity.latency_ms,
            status=entity.status.value,
            cache_hit=entity.cache_hit,
            fallback_count=entity.fallback_count,
            error_message=entity.error_message,
        )

    async def list_for_tenant(
        self,
        *,
        tenant_id: UUID | None,
        limit: int,
        cursor: UUID | None,
    ) -> list[LLMRequestLog]:
        stmt = select(LLMRequestLogModel).where(LLMRequestLogModel.tenant_id == tenant_id)
        if cursor is not None:
            cursor_model = await self._session.get(LLMRequestLogModel, cursor)
            if cursor_model is not None:
                stmt = stmt.where(LLMRequestLogModel.created_at < cursor_model.created_at)
        stmt = stmt.order_by(LLMRequestLogModel.created_at.desc()).limit(limit)
        result = await self._session.execute(stmt)
        return [self._to_entity(model) for model in result.scalars().all()]

    async def stats_since(self, since: datetime, *, tenant_id: UUID | None) -> LLMUsageStats:
        stmt = select(
            func.count(LLMRequestLogModel.id),
            func.coalesce(func.sum(func.cast(LLMRequestLogModel.cache_hit, Integer)), 0),
            func.coalesce(func.sum(LLMRequestLogModel.fallback_count), 0),
            func.coalesce(
                func.sum(
                    func.cast(LLMRequestLogModel.status == RequestStatus.ERROR.value, Integer)
                ),
                0,
            ),
            func.coalesce(func.sum(LLMRequestLogModel.total_tokens), 0),
            func.coalesce(func.sum(LLMRequestLogModel.cost_usd), 0),
            func.coalesce(func.avg(LLMRequestLogModel.latency_ms), 0.0),
        ).where(LLMRequestLogModel.created_at >= since)
        if tenant_id is not None:
            stmt = stmt.where(LLMRequestLogModel.tenant_id == tenant_id)

        result = await self._session.execute(stmt)
        total, cache_hits, fallback, errors, tokens, cost, avg_latency = result.one()
        return LLMUsageStats(
            total_requests=total,
            cache_hit_count=cache_hits,
            fallback_count=fallback,
            error_count=errors,
            total_tokens=tokens,
            total_cost_usd=float(cost),
            average_latency_ms=float(avg_latency),
        )
