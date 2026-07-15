"""Node 13: Final Formatter — the terminal node. Assembles the run's
`metadata` summary (status, confidence, counts) from whatever the
pipeline produced so far. Reached either via the normal linear path or
via the `hybrid_retrieval`-failure early-exit edge, so it must handle a
state with many fields still unset.
"""

from app.modules.workflow.domain.state import WorkflowState


async def final_formatter_node(state: WorkflowState) -> dict[str, object]:
    errors = state.get("errors", [])
    degraded = bool(errors) or state.get("retrieval_degraded", False)

    metadata = {
        "status": "degraded" if degraded else "completed",
        "confidence": state.get("confidence", 0.0),
        "citation_count": len(state.get("citations", [])),
        "context_block_count": len(state.get("context_blocks", [])),
        "diagram_requested": bool(state.get("diagram_requests")),
        "selected_model": state.get("selected_model"),
        "validation_status": state.get("validation_status"),
        "error_count": len(errors),
    }
    return {
        "metadata": metadata,
        "completed_nodes": [*state.get("completed_nodes", []), "final_formatter"],
    }
