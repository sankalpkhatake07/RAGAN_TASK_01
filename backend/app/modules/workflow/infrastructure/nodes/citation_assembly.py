"""Node 11: Citation Assembly — a deterministic transform from the
retrieved context blocks to a citation list. No LLM call, no citation
*engine* (explicitly out of scope per the Milestone 8 spec) — just
structural extraction of what's already in `state["context_blocks"]`.
"""

from app.modules.workflow.domain.state import WorkflowState


async def citation_assembly_node(state: WorkflowState) -> dict[str, object]:
    citations = [
        {
            "chunk_ids": block.get("chunk_ids", []),
            "chapter": block.get("chapter"),
            "section": block.get("section"),
            "score": block.get("score"),
        }
        for block in state.get("context_blocks", [])
    ]
    return {
        "citations": citations,
        "completed_nodes": [*state.get("completed_nodes", []), "citation_assembly"],
    }
