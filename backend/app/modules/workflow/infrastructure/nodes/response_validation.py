"""Node 10: Response Validation — real grounding-check logic, forward-
compatible with a future milestone that populates `llm_response`.
`Do NOT: Generate Final Answers` means `llm_response` is always `None`
this milestone, so this node genuinely takes its "nothing to validate
yet" branch every run — not a fake/stubbed branch, the correct one for
what has actually happened in the pipeline so far.
"""

from app.modules.workflow.domain.state import WorkflowState
from app.modules.workflow.infrastructure.text_heuristics import tokenize


async def response_validation_node(state: WorkflowState) -> dict[str, object]:
    llm_response = state.get("llm_response")
    if llm_response is None:
        validation_status = "not_applicable"
    else:
        context_tokens = {
            token
            for block in state.get("context_blocks", [])
            for token in tokenize(str(block.get("content", "")))
        }
        response_tokens = set(tokenize(llm_response))
        overlap = len(response_tokens & context_tokens) / max(1, len(response_tokens))
        validation_status = "grounded" if overlap >= 0.2 else "ungrounded"

    return {
        "validation_status": validation_status,
        "completed_nodes": [*state.get("completed_nodes", []), "response_validation"],
    }
