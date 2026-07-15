"""The shared hybrid-retrieval pipeline (design explanation §1) —
embed → dense search → sparse search → RRF fusion → re-rank → score
fusion → threshold → persist. Both `SearchUseCase` and
`RetrieveContextUseCase` run this identically and only differ in how
they shape the final response (raw ranked results vs. assembled
context), so search behavior and logging never drift between the two
endpoints.
"""

import time
from dataclasses import dataclass
from typing import cast
from uuid import UUID

from app.core.config import Settings
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.chunking.application.dtos import ChunkSummary, SearchChunksRequest
from app.modules.chunking.application.use_cases.get_chunks_by_ids_use_case import (
    GetChunksByIdsRequest,
    GetChunksByIdsUseCase,
)
from app.modules.chunking.application.use_cases.search_use_case import SearchChunksByKeywordUseCase
from app.modules.embedding.application.use_cases.embed_query_use_case import (
    EmbedQueryRequest,
    EmbedQueryUseCase,
)
from app.modules.retrieval.application.dtos import SearchFiltersRequest
from app.modules.retrieval.domain.entities import RetrievalLog, SearchQuery
from app.modules.retrieval.domain.ports.reranker import ReRankerPort
from app.modules.retrieval.domain.value_objects import RetrievalFilters
from app.modules.retrieval.infrastructure.context_builder import ScoredChunk
from app.modules.retrieval.infrastructure.fusion import reciprocal_rank_fusion
from app.modules.retrieval.infrastructure.qdrant_search_client import QdrantSearchClient
from app.modules.retrieval.infrastructure.retrieval_cache import (
    CachedRanking,
    RetrievalCache,
    hash_query,
)
from app.modules.retrieval.infrastructure.unit_of_work import RetrievalUnitOfWork

_AUDIT_ACTION_SEARCHED = "retrieval.search_executed"


@dataclass(frozen=True, slots=True)
class PipelineResult:
    search_query_id: UUID
    scored_chunks: list[ScoredChunk]
    confidence_score: float
    cache_hit: bool
    latency_ms: int


def _to_retrieval_filters(
    filters: SearchFiltersRequest, tenant_id: UUID | None
) -> RetrievalFilters:
    return RetrievalFilters(
        subject=filters.subject,
        chapter=filters.chapter,
        topic=filters.topic,
        grade=filters.grade,
        language=filters.language,
        processing_job_id=filters.processing_job_id,
        version=filters.version,
        tenant_id=tenant_id,
    )


def _filters_as_dict(filters: SearchFiltersRequest) -> dict[str, object]:
    return {
        "subject": filters.subject,
        "chapter": filters.chapter,
        "topic": filters.topic,
        "grade": filters.grade,
        "language": filters.language,
        "processing_job_id": str(filters.processing_job_id) if filters.processing_job_id else None,
        "version": filters.version,
    }


def _normalize(scores: dict[UUID, float]) -> dict[UUID, float]:
    if not scores:
        return {}
    max_score = max(scores.values())
    if max_score <= 0:
        return dict.fromkeys(scores, 0.0)
    return {chunk_id: value / max_score for chunk_id, value in scores.items()}


class HybridRetrievalPipeline:
    def __init__(
        self,
        uow: RetrievalUnitOfWork,
        embed_query_use_case: EmbedQueryUseCase,
        qdrant_search_client: QdrantSearchClient,
        chunking_search_use_case: SearchChunksByKeywordUseCase,
        get_chunks_by_ids_use_case: GetChunksByIdsUseCase,
        reranker: ReRankerPort,
        cache: RetrievalCache,
        settings: Settings,
    ) -> None:
        self._uow = uow
        self._embed_query_use_case = embed_query_use_case
        self._qdrant_search_client = qdrant_search_client
        self._chunking_search_use_case = chunking_search_use_case
        self._get_chunks_by_ids_use_case = get_chunks_by_ids_use_case
        self._reranker = reranker
        self._cache = cache
        self._settings = settings

    async def run(
        self,
        *,
        actor_id: UUID,
        tenant_id: UUID | None,
        query_text: str,
        filters: SearchFiltersRequest,
        top_k: int,
    ) -> PipelineResult:
        start = time.monotonic()
        filters_dict = _filters_as_dict(filters)
        cache_key = hash_query(query_text, filters_dict, top_k)

        cached = await self._cache.get_ranking(cache_key)
        embedding_version_id: UUID | None
        if cached is not None:
            ranked = [(UUID(str(cid)), cast(float, score)) for cid, score in cached["ranked"]]
            dense_count = cached["dense_count"]
            sparse_count = cached["sparse_count"]
            fused_count = cached["fused_count"]
            cached_version_id = cached["embedding_version_id"]
            embedding_version_id = UUID(cached_version_id) if cached_version_id else None
            cache_hit = True
        else:
            retrieval_filters = _to_retrieval_filters(filters, tenant_id)

            embedded = await self._embed_query_use_case.execute(
                EmbedQueryRequest(query_text=query_text)
            )
            embedding_version_id = embedded.embedding_version_id

            dense_matches = await self._qdrant_search_client.search(
                embedded.collection_name,
                vector=embedded.vector,
                limit=self._settings.retrieval_dense_candidate_limit,
                query_filter=self._qdrant_search_client.build_filter(retrieval_filters),
            )
            sparse_results = await self._chunking_search_use_case.execute(
                SearchChunksRequest(
                    query_text=query_text,
                    subject=filters.subject,
                    chapter=filters.chapter,
                    topic=filters.topic,
                    grade=filters.grade,
                    language=filters.language,
                    processing_job_id=filters.processing_job_id,
                    version=filters.version,
                    limit=self._settings.retrieval_sparse_candidate_limit,
                )
            )

            dense_count = len(dense_matches)
            sparse_count = len(sparse_results)

            dense_ranked_ids = [match.chunk_id for match in dense_matches]
            sparse_ranked_ids = [result.chunk.id for result in sparse_results]
            fused_scores = reciprocal_rank_fusion([dense_ranked_ids, sparse_ranked_ids])
            fused_count = len(fused_scores)

            candidate_ids = list(fused_scores.keys())
            candidate_chunks = await self._get_chunks_by_ids_use_case.execute(
                GetChunksByIdsRequest(chunk_ids=candidate_ids)
            )
            content_by_id = {chunk.id: chunk.content for chunk in candidate_chunks}

            rerank_texts = [content_by_id.get(chunk_id, "") for chunk_id in candidate_ids]
            rerank_raw_scores = await self._reranker.score(query_text, rerank_texts)
            rerank_scores = dict(zip(candidate_ids, rerank_raw_scores, strict=True))

            normalized_fused = _normalize(fused_scores)
            normalized_rerank = _normalize(rerank_scores)

            final_scores = {
                chunk_id: (
                    self._settings.retrieval_rrf_weight * normalized_fused.get(chunk_id, 0.0)
                    + self._settings.retrieval_rerank_weight * normalized_rerank.get(chunk_id, 0.0)
                )
                for chunk_id in candidate_ids
            }

            ranked = sorted(
                (
                    (chunk_id, score)
                    for chunk_id, score in final_scores.items()
                    if score >= self._settings.retrieval_similarity_threshold
                ),
                key=lambda pair: pair[1],
                reverse=True,
            )[:top_k]

            await self._cache.set_ranking(
                cache_key,
                CachedRanking(
                    ranked=[[str(chunk_id), score] for chunk_id, score in ranked],
                    dense_count=dense_count,
                    sparse_count=sparse_count,
                    fused_count=fused_count,
                    embedding_version_id=str(embedding_version_id)
                    if embedding_version_id
                    else None,
                ),
            )
            cache_hit = False

        scored_chunks = await self._hydrate(ranked)
        confidence_score = ranked[0][1] if ranked else 0.0
        latency_ms = int((time.monotonic() - start) * 1000)

        search_query_id = await self._persist_log(
            actor_id=actor_id,
            tenant_id=tenant_id,
            query_text=query_text,
            filters_dict=filters_dict,
            top_k=top_k,
            embedding_version_id=embedding_version_id,
            dense_count=dense_count,
            sparse_count=sparse_count,
            fused_count=fused_count,
            final_count=len(ranked),
            confidence_score=confidence_score,
            cache_hit=cache_hit,
            latency_ms=latency_ms,
            result_chunk_ids=[chunk_id for chunk_id, _ in ranked],
        )

        return PipelineResult(
            search_query_id=search_query_id,
            scored_chunks=scored_chunks,
            confidence_score=confidence_score,
            cache_hit=cache_hit,
            latency_ms=latency_ms,
        )

    async def _hydrate(self, ranked: list[tuple[UUID, float]]) -> list[ScoredChunk]:
        if not ranked:
            return []
        chunk_ids = [chunk_id for chunk_id, _ in ranked]
        chunks = await self._get_chunks_by_ids_use_case.execute(
            GetChunksByIdsRequest(chunk_ids=chunk_ids)
        )
        chunks_by_id: dict[UUID, ChunkSummary] = {chunk.id: chunk for chunk in chunks}
        score_by_id = dict(ranked)
        return [
            ScoredChunk(chunk=chunks_by_id[chunk_id], score=score_by_id[chunk_id])
            for chunk_id in chunk_ids
            if chunk_id in chunks_by_id
        ]

    async def _persist_log(
        self,
        *,
        actor_id: UUID,
        tenant_id: UUID | None,
        query_text: str,
        filters_dict: dict[str, object],
        top_k: int,
        embedding_version_id: UUID | None,
        dense_count: int,
        sparse_count: int,
        fused_count: int,
        final_count: int,
        confidence_score: float,
        cache_hit: bool,
        latency_ms: int,
        result_chunk_ids: list[UUID],
    ) -> UUID:
        async with self._uow:
            search_query = await self._uow.search_queries.add(
                SearchQuery(
                    tenant_id=tenant_id,
                    actor_id=actor_id,
                    query_text=query_text,
                    filters=filters_dict,
                    top_k=top_k,
                )
            )
            await self._uow.retrieval_logs.add(
                RetrievalLog(
                    search_query_id=search_query.id,
                    embedding_version_id=embedding_version_id,
                    dense_result_count=dense_count,
                    sparse_result_count=sparse_count,
                    fused_result_count=fused_count,
                    final_result_count=final_count,
                    confidence_score=confidence_score,
                    cache_hit=cache_hit,
                    latency_ms=latency_ms,
                    result_chunk_ids=result_chunk_ids,
                )
            )
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=tenant_id,
                    actor_id=actor_id,
                    action=_AUDIT_ACTION_SEARCHED,
                    target_type="search_query",
                    target_id=search_query.id,
                )
            )
            await self._uow.commit()

        return search_query.id
