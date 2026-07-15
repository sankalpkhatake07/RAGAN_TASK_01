"""Node 7: Context Compression — workflow-level token re-budgeting on
the already-retrieved blocks, reserving room for the conversation
history and system instructions `prompt_builder` adds next. Retrieval's
own `compress_to_budget` (Milestone 7) has no notion of either; this is
genuine additional work, not a re-run of retrieval's compression.
"""

from app.modules.retrieval.domain.constants import CHARACTERS_PER_TOKEN_ESTIMATE
from app.modules.workflow.domain.constants import (
    CONVERSATION_HISTORY_RESERVE_TOKENS,
    SYSTEM_INSTRUCTIONS_RESERVE_TOKENS,
)
from app.modules.workflow.domain.state import WorkflowState


async def context_compression_node(state: WorkflowState) -> dict[str, object]:
    history = state.get("conversation_history", [])
    history_tokens = sum(
        max(1, round(len(turn.get("content", "")) / CHARACTERS_PER_TOKEN_ESTIMATE))
        for turn in history
    )
    reserved = SYSTEM_INSTRUCTIONS_RESERVE_TOKENS + min(
        history_tokens, CONVERSATION_HISTORY_RESERVE_TOKENS
    )
    remaining_budget = max(0, state.get("total_estimated_tokens", 0) - reserved)

    blocks = state.get("reranked_chunks", [])
    kept_blocks: list[dict[str, object]] = []
    running_tokens = 0
    for block in blocks:
        content_length = len(str(block.get("content", "")))
        block_tokens = max(1, round(content_length / CHARACTERS_PER_TOKEN_ESTIMATE))
        if running_tokens + block_tokens > remaining_budget and kept_blocks:
            break
        kept_blocks.append(block)
        running_tokens += block_tokens

    return {
        "context_blocks": kept_blocks,
        "total_estimated_tokens": running_tokens,
        "completed_nodes": [*state.get("completed_nodes", []), "context_compression"],
    }
