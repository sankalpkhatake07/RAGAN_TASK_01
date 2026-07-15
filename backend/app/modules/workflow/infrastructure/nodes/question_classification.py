"""Node 2: Question Classification — deterministic subject/intent
tagging (no LLM call; design explanation's per-node honesty table).
"""

from app.modules.workflow.domain.state import WorkflowState
from app.modules.workflow.infrastructure.text_heuristics import (
    classify_intent,
    classify_subject,
    tokenize,
)


async def question_classification_node(state: WorkflowState) -> dict[str, object]:
    tokens = set(tokenize(state.get("question", "")))
    classification = {
        "subject": classify_subject(tokens),
        "intent": classify_intent(tokens),
    }
    return {
        "classification": classification,
        "completed_nodes": [*state.get("completed_nodes", []), "question_classification"],
    }
