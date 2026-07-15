"""Workflow module constants."""

from typing import Final

from app.modules.workflow.domain.enums import NodeName

WORKFLOW_VERSION: Final[int] = 1
"""Bumped whenever the graph's node set or edge structure changes
meaningfully — mirrors `app.modules.chunking.domain.constants.
CHUNKING_PIPELINE_VERSION`. Recorded on every `WorkflowExecution` so a
future graph-shape change is detectable against historical executions
(Workflow Versioning, design explanation's Implement list)."""

NODE_ORDER: Final[tuple[NodeName, ...]] = (
    NodeName.QUESTION_RECEIVED,
    NodeName.QUESTION_CLASSIFICATION,
    NodeName.QUERY_EXPANSION,
    NodeName.METADATA_FILTERING,
    NodeName.HYBRID_RETRIEVAL,
    NodeName.RE_RANKING,
    NodeName.CONTEXT_COMPRESSION,
    NodeName.PROMPT_BUILDER,
    NodeName.LLM_ROUTER,
    NodeName.RESPONSE_VALIDATION,
    NodeName.CITATION_ASSEMBLY,
    NodeName.DIAGRAM_DECISION,
    NodeName.FINAL_FORMATTER,
)
"""The canonical linear order (design explanation §1) — the graph's
default edges connect each node to the next in this tuple, with a
documented early-exit fallback edge from `HYBRID_RETRIEVAL` straight to
`FINAL_FORMATTER` when retrieval fails after exhausting retries."""

DEFAULT_NODE_TIMEOUT_SECONDS: Final[int] = 30
DEFAULT_MAX_NODE_RETRIES: Final[int] = 3
DEFAULT_CIRCUIT_BREAKER_FAILURE_THRESHOLD: Final[int] = 5
DEFAULT_CIRCUIT_BREAKER_COOLDOWN_SECONDS: Final[int] = 60

GENERATION_CAPABILITY_TAG: Final[str] = "generation"
"""The `AIModel.capability_tags` value `llm_router` resolves against
(design explanation §1's `llm_router` row)."""

WORKFLOW_CONFIDENCE_GATE: Final[float] = 0.15
"""The `re_ranking` node's own confidence floor — distinct from, and
applied on top of, retrieval's already-internally-applied
`DEFAULT_SIMILARITY_THRESHOLD`. Below this, the workflow marks the
execution `retrieval_degraded` rather than re-querying (design
explanation's non-redundant-retrieval resolution)."""

CONVERSATION_HISTORY_RESERVE_TOKENS: Final[int] = 500
SYSTEM_INSTRUCTIONS_RESERVE_TOKENS: Final[int] = 300
"""Reserved out of `RetrieveContextRequest.token_budget` so
`context_compression`'s workflow-level re-budgeting leaves room for the
conversation history and system instructions the `prompt_builder` node
adds afterward — retrieval itself has no notion of either."""
