"""Hybrid search (design explanation — REST APIs: "Search"). Returns
raw ranked results; no context assembly (see `RetrieveContextUseCase`
for that)."""

from app.application.use_case import UseCase
from app.modules.retrieval.application.dtos import SearchRequest, SearchResponse, SearchResultItem
from app.modules.retrieval.application.pipeline import HybridRetrievalPipeline


class SearchUseCase(UseCase[SearchRequest, SearchResponse]):
    def __init__(self, pipeline: HybridRetrievalPipeline) -> None:
        self._pipeline = pipeline

    async def execute(self, request: SearchRequest) -> SearchResponse:
        result = await self._pipeline.run(
            actor_id=request.actor_id,
            tenant_id=request.tenant_id,
            query_text=request.query_text,
            filters=request.filters,
            top_k=request.top_k,
        )

        results = [
            SearchResultItem(
                chunk_id=scored.chunk.id,
                processing_job_id=scored.chunk.processing_job_id,
                content=scored.chunk.content,
                score=scored.score,
                chunk_type=scored.chunk.metadata.chunk_type if scored.chunk.metadata else None,
                chapter=scored.chunk.metadata.chapter if scored.chunk.metadata else None,
                section=scored.chunk.metadata.section if scored.chunk.metadata else None,
            )
            for scored in result.scored_chunks
        ]

        return SearchResponse(
            search_query_id=result.search_query_id,
            results=results,
            confidence_score=result.confidence_score,
            cache_hit=result.cache_hit,
            latency_ms=result.latency_ms,
        )
