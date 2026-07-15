"""Node 6: Re-ranking — a workflow-level confidence gate applied on top
of retrieval's already-internally-reranked results (design
explanation's non-redundant-retrieval resolution). Does not re-query,
re-embed, or re-score chunks — retrieval already did that; this node's
genuine additional work is deciding whether the *workflow* should
proceed with the result or mark it degraded and fall through to
`final_formatter`.
"""

from app.modules.workflow.domain.constants import WORKFLOW_CONFIDENCE_GATE
from app.modules.workflow.domain.state import WorkflowState


async def re_ranking_node(state: WorkflowState) -> dict[str, object]:
    confidence = state.get("confidence", 0.0)
    retrieved_chunks = state.get("retrieved_chunks", [])
    degraded = confidence < WORKFLOW_CONFIDENCE_GATE or not retrieved_chunks
    return {
        "reranked_chunks": retrieved_chunks,
        "retrieval_degraded": degraded,
        "completed_nodes": [*state.get("completed_nodes", []), "re_ranking"],
    }
