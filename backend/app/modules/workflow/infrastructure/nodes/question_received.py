"""Node 1: Question Received — entry-point validation/normalization.

No prior node produced `state`; this one only validates and normalizes
what the executor seeded (`question`, `conversation_history`,
`tenant_id`, `actor_id`) before the rest of the pipeline runs.
"""

from app.modules.workflow.domain.state import WorkflowState


async def question_received_node(state: WorkflowState) -> dict[str, object]:
    question = state.get("question", "").strip()
    if not question:
        return {"errors": [{"node": "question_received", "message": "empty question"}]}
    return {
        "question": question,
        "completed_nodes": [*state.get("completed_nodes", []), "question_received"],
    }
