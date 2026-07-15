"""Node 8: Prompt Builder — assembles a sectioned prompt object, never
a single flat string (SECURITY.md §5's prompt-injection-surface
reduction: context/history/question stay in separate fields so a
downstream generation call, when a future milestone adds one, can
apply per-section trust levels instead of parsing them back out of one
blob). No LLM call — this only builds the object.
"""

from app.modules.workflow.domain.state import WorkflowState

_SYSTEM_INSTRUCTIONS = (
    "You are Study Matrix's AI Doubt Solving Assistant. Answer strictly "
    "using the provided context. Cite sources. If the context does not "
    "contain the answer, say so explicitly rather than guessing."
)


async def prompt_builder_node(state: WorkflowState) -> dict[str, object]:
    context_text = "\n\n".join(
        str(block.get("content", "")) for block in state.get("context_blocks", [])
    )
    prompt = {
        "system": _SYSTEM_INSTRUCTIONS,
        "context": context_text,
        "history": state.get("conversation_history", []),
        "question": state.get("question", ""),
    }
    return {
        "prompt": prompt,
        "completed_nodes": [*state.get("completed_nodes", []), "prompt_builder"],
    }
