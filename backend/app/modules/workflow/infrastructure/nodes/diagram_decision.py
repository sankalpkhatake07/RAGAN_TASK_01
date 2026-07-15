"""Node 12: Diagram Decision — deterministic keyword heuristic deciding
whether the final response should request a diagram. Produces a
*request* only (`diagram_requests`); actual diagram generation is a
separate, out-of-scope module this milestone never calls.
"""

from app.modules.workflow.domain.state import WorkflowState
from app.modules.workflow.infrastructure.text_heuristics import tokenize

_DIAGRAM_TRIGGER_WORDS = frozenset(
    {"diagram", "draw", "structure", "circuit", "graph", "shape", "sketch", "illustrate", "figure"}
)


async def diagram_decision_node(state: WorkflowState) -> dict[str, object]:
    tokens = set(tokenize(state.get("question", "")))
    triggered = tokens & _DIAGRAM_TRIGGER_WORDS

    diagram_requests: list[dict[str, object]] = []
    if triggered:
        classification = state.get("classification") or {}
        diagram_requests.append(
            {
                "requested": True,
                "trigger_keywords": sorted(triggered),
                "subject": classification.get("subject"),
            }
        )

    return {
        "diagram_requests": diagram_requests,
        "completed_nodes": [*state.get("completed_nodes", []), "diagram_decision"],
    }
