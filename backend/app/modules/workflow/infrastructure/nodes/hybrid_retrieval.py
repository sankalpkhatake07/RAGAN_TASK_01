"""Node 5: Hybrid Retrieval — the one and only call into Milestone 7's
published `RetrieveContextUseCase`. Runs dense+sparse+RRF-fusion+
re-rank+threshold+dedupe+parent-child-merge+token-budget-compression as
ONE atomic call; `re_ranking`/`context_compression` downstream do
genuine *additional* workflow-level work on the result rather than
re-querying (design explanation's non-redundant-retrieval resolution).
"""

from collections.abc import Awaitable, Callable
from typing import cast
from uuid import UUID

from app.modules.retrieval.application.dtos import (
    RetrieveContextRequest,
    RetrieveContextResponse,
    SearchFiltersRequest,
)
from app.modules.retrieval.domain.constants import DEFAULT_CONTEXT_TOKEN_BUDGET
from app.modules.workflow.domain.constants import (
    CONVERSATION_HISTORY_RESERVE_TOKENS,
    SYSTEM_INSTRUCTIONS_RESERVE_TOKENS,
)
from app.modules.workflow.domain.state import WorkflowState
from app.modules.workflow.infrastructure.node_factory import RawNodeFn

RetrieveContextFn = Callable[[RetrieveContextRequest], Awaitable[RetrieveContextResponse]]


def make_hybrid_retrieval_node(execute: RetrieveContextFn) -> RawNodeFn:
    async def hybrid_retrieval_node(state: WorkflowState) -> dict[str, object]:
        filters_raw = state.get("retrieval_filters") or {}
        subject = cast("str | None", filters_raw.get("subject"))
        request = RetrieveContextRequest(
            actor_id=UUID(state["actor_id"]),
            tenant_id=UUID(state["tenant_id"]) if state.get("tenant_id") else None,
            query_text=state.get("expanded_query") or state.get("question", ""),
            filters=SearchFiltersRequest(subject=subject),
            token_budget=DEFAULT_CONTEXT_TOKEN_BUDGET
            - CONVERSATION_HISTORY_RESERVE_TOKENS
            - SYSTEM_INSTRUCTIONS_RESERVE_TOKENS,
        )
        response = await execute(request)
        retrieved_chunks = [
            {
                "content": block.content,
                "chunk_ids": [str(cid) for cid in block.chunk_ids],
                "score": block.score,
                "chunk_type": block.chunk_type,
                "chapter": block.chapter,
                "section": block.section,
            }
            for block in response.blocks
        ]
        return {
            "retrieved_chunks": retrieved_chunks,
            "search_query_id": str(response.search_query_id),
            "confidence": response.confidence_score,
            "context_blocks": retrieved_chunks,
            "total_estimated_tokens": response.total_estimated_tokens,
            "completed_nodes": [*state.get("completed_nodes", []), "hybrid_retrieval"],
        }

    return hybrid_retrieval_node
