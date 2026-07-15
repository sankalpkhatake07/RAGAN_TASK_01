"""SQLAlchemy repository adapters implementing every retrieval
repository port."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Integer, func, select

from app.infrastructure.db.repository import BaseSQLAlchemyRepository
from app.modules.retrieval.domain.entities import RetrievalLog, SearchQuery
from app.modules.retrieval.domain.ports.repositories import (
    RetrievalLogRepositoryPort,
    RetrievalStats,
    SearchQueryRepositoryPort,
)
from app.modules.retrieval.infrastructure.models import RetrievalLogModel, SearchQueryModel


class SearchQueryRepository(
    BaseSQLAlchemyRepository[SearchQuery, SearchQueryModel], SearchQueryRepositoryPort
):
    model_type = SearchQueryModel

    def _to_entity(self, model: SearchQueryModel) -> SearchQuery:
        return SearchQuery(
            id=model.id,
            tenant_id=model.tenant_id,
            actor_id=model.actor_id,
            query_text=model.query_text,
            filters=dict(model.filters),
            top_k=model.top_k,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: SearchQuery) -> SearchQueryModel:
        return SearchQueryModel(
            id=entity.id,
            tenant_id=entity.tenant_id,
            actor_id=entity.actor_id,
            query_text=entity.query_text,
            filters=dict(entity.filters),
            top_k=entity.top_k,
        )

    async def get_by_id_for_tenant(
        self, search_query_id: UUID, *, tenant_id: UUID | None
    ) -> SearchQuery | None:
        result = await self._session.execute(
            select(SearchQueryModel).where(
                SearchQueryModel.id == search_query_id, SearchQueryModel.tenant_id == tenant_id
            )
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None


class RetrievalLogRepository(
    BaseSQLAlchemyRepository[RetrievalLog, RetrievalLogModel], RetrievalLogRepositoryPort
):
    model_type = RetrievalLogModel

    def _to_entity(self, model: RetrievalLogModel) -> RetrievalLog:
        return RetrievalLog(
            id=model.id,
            search_query_id=model.search_query_id,
            embedding_version_id=model.embedding_version_id,
            dense_result_count=model.dense_result_count,
            sparse_result_count=model.sparse_result_count,
            fused_result_count=model.fused_result_count,
            final_result_count=model.final_result_count,
            confidence_score=model.confidence_score,
            cache_hit=model.cache_hit,
            latency_ms=model.latency_ms,
            result_chunk_ids=[UUID(cid) for cid in model.result_chunk_ids],
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: RetrievalLog) -> RetrievalLogModel:
        return RetrievalLogModel(
            id=entity.id,
            search_query_id=entity.search_query_id,
            embedding_version_id=entity.embedding_version_id,
            dense_result_count=entity.dense_result_count,
            sparse_result_count=entity.sparse_result_count,
            fused_result_count=entity.fused_result_count,
            final_result_count=entity.final_result_count,
            confidence_score=entity.confidence_score,
            cache_hit=entity.cache_hit,
            latency_ms=entity.latency_ms,
            result_chunk_ids=[str(cid) for cid in entity.result_chunk_ids],
        )

    async def get_by_search_query_id(self, search_query_id: UUID) -> RetrievalLog | None:
        result = await self._session.execute(
            select(RetrievalLogModel).where(RetrievalLogModel.search_query_id == search_query_id)
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def stats_since(self, since: datetime, *, tenant_id: UUID | None) -> RetrievalStats:
        stmt = (
            select(
                func.count(RetrievalLogModel.id),
                func.coalesce(func.sum(func.cast(RetrievalLogModel.cache_hit, Integer)), 0),
                func.coalesce(func.avg(RetrievalLogModel.latency_ms), 0.0),
                func.coalesce(func.avg(RetrievalLogModel.confidence_score), 0.0),
            )
            .join(SearchQueryModel, SearchQueryModel.id == RetrievalLogModel.search_query_id)
            .where(RetrievalLogModel.created_at >= since)
        )
        if tenant_id is not None:
            stmt = stmt.where(SearchQueryModel.tenant_id == tenant_id)

        result = await self._session.execute(stmt)
        total, cache_hits, avg_latency, avg_confidence = result.one()
        return RetrievalStats(
            total_searches=total,
            cache_hit_count=cache_hits,
            average_latency_ms=float(avg_latency),
            average_confidence_score=float(avg_confidence),
        )
