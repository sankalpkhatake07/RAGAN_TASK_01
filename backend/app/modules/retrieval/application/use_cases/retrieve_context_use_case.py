"""Retrieve Context (design explanation — REST APIs): runs the identical
hybrid-retrieval pipeline `SearchUseCase` does, then applies context
assembly (duplicate removal, parent-child merge, token-budget
compression) on top."""

from app.application.use_case import UseCase
from app.modules.retrieval.application.dtos import (
    ContextBlockResult,
    RetrieveContextRequest,
    RetrieveContextResponse,
)
from app.modules.retrieval.application.pipeline import HybridRetrievalPipeline
from app.modules.retrieval.domain.constants import CHARACTERS_PER_TOKEN_ESTIMATE
from app.modules.retrieval.infrastructure.context_builder import (
    compress_to_budget,
    deduplicate,
    merge_parent_child,
)


class RetrieveContextUseCase(UseCase[RetrieveContextRequest, RetrieveContextResponse]):
    def __init__(self, pipeline: HybridRetrievalPipeline) -> None:
        self._pipeline = pipeline

    async def execute(self, request: RetrieveContextRequest) -> RetrieveContextResponse:
        result = await self._pipeline.run(
            actor_id=request.actor_id,
            tenant_id=request.tenant_id,
            query_text=request.query_text,
            filters=request.filters,
            top_k=request.top_k,
        )

        deduplicated = deduplicate(result.scored_chunks)
        merged = merge_parent_child(deduplicated)
        compressed = compress_to_budget(merged, token_budget=request.token_budget)

        blocks = [
            ContextBlockResult(
                content=block.content,
                chunk_ids=block.chunk_ids,
                score=block.score,
                chunk_type=block.chunk_type,
                chapter=block.chapter,
                section=block.section,
            )
            for block in compressed
        ]
        total_estimated_tokens = sum(
            max(1, round(len(b.content) / CHARACTERS_PER_TOKEN_ESTIMATE)) for b in compressed
        )

        return RetrieveContextResponse(
            search_query_id=result.search_query_id,
            blocks=blocks,
            confidence_score=result.confidence_score,
            total_estimated_tokens=total_estimated_tokens,
            cache_hit=result.cache_hit,
            latency_ms=result.latency_ms,
        )
