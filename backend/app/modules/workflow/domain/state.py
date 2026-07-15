"""`WorkflowState` — the LangGraph graph's working-memory shape (design
explanation §4).

A `TypedDict`, LangGraph's native and most efficient state shape (avoids
a Pydantic-model-per-node-update serialization cost) — converted to/from
real dataclasses at the application-layer boundary
(`app.modules.workflow.application`), per CODING_STANDARDS.md §11's
"Pydantic/TypedDict only at the outer boundary" rule. Every field is
optional (`total=False`) since a node only ever returns a *partial*
state update, LangGraph's own merge contract.
"""

from typing import TypedDict


class WorkflowState(TypedDict, total=False):
    # Set at entry (question_received)
    question: str
    conversation_history: list[dict[str, str]]
    tenant_id: str | None
    actor_id: str

    # question_classification
    classification: dict[str, str] | None
    """`{"subject": ..., "intent": ...}` — both `str | None` in practice."""

    # query_expansion
    expanded_query: str | None

    # metadata_filtering
    retrieval_filters: dict[str, object] | None

    # hybrid_retrieval
    retrieved_chunks: list[dict[str, object]]
    """Each item mirrors `retrieval.application.dtos.SearchResultItem`'s
    fields, serialized to plain JSON-safe primitives."""

    search_query_id: str | None
    confidence: float

    # re_ranking
    reranked_chunks: list[dict[str, object]]
    retrieval_degraded: bool

    # context_compression
    context_blocks: list[dict[str, object]]
    total_estimated_tokens: int

    # prompt_builder
    prompt: dict[str, object] | None
    """A sectioned prompt object: `{"system": ..., "context": ...,
    "history": ..., "question": ...}` — never a single flat string
    (SECURITY.md §5's prompt-injection-surface reduction)."""

    # llm_router
    selected_model: dict[str, object] | None
    """`{"model_id", "model_version_id", "name", "provider",
    "version_label", "cost_per_1k_tokens"}` — a *selection*, never
    invoked this milestone (design explanation §1)."""

    # response_validation
    llm_response: str | None
    """Always `None` this milestone — no generation call is ever made."""

    validation_status: str

    # citation_assembly
    citations: list[dict[str, object]]

    # diagram_decision
    diagram_requests: list[dict[str, object]]

    # final_formatter
    metadata: dict[str, object]

    # Cross-cutting (Execution Trace / Checkpoint / Retry)
    completed_nodes: list[str]
    errors: list[dict[str, object]]
