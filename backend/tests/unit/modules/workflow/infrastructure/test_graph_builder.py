"""Unit tests for `WorkflowGraphBuilder.build()` — the compiled LangGraph
`StateGraph`, exercised end-to-end via `ainvoke`/`astream` with fake node
dependencies. The most important behavior in this module: the
conditional early-exit edge from `hybrid_retrieval` straight to
`final_formatter` when retrieval fails after exhausting retries, instead
of crashing the whole run.
"""

from typing import cast
from uuid import uuid4

from app.infrastructure.resilience.circuit_breaker import CircuitBreaker
from app.modules.ai_platform.application.dtos import ResolveActiveModelRequest, ResolvedModel
from app.modules.retrieval.application.dtos import (
    ContextBlockResult,
    RetrieveContextRequest,
    RetrieveContextResponse,
)
from app.modules.workflow.domain.state import WorkflowState
from app.modules.workflow.infrastructure.graph_builder import WorkflowGraphBuilder
from app.modules.workflow.infrastructure.node_registry import NodeDependencies


def _seed_state(*, question: str = "What is gravity?") -> WorkflowState:
    return cast(
        "WorkflowState",
        {
            "question": question,
            "conversation_history": [],
            "tenant_id": None,
            "actor_id": str(uuid4()),
            "completed_nodes": [],
            "errors": [],
        },
    )


async def _fake_retrieve_context(request: RetrieveContextRequest) -> RetrieveContextResponse:
    return RetrieveContextResponse(
        search_query_id=uuid4(),
        blocks=[
            ContextBlockResult(
                content="Gravity is a force of attraction between masses.",
                chunk_ids=[uuid4()],
                score=0.9,
                chunk_type="paragraph",
                chapter="Ch1",
                section="1.1",
            )
        ],
        confidence_score=0.9,
        total_estimated_tokens=50,
        cache_hit=False,
        latency_ms=5,
    )


async def _fake_resolve_active_model(request: ResolveActiveModelRequest) -> ResolvedModel:
    return ResolvedModel(
        model_id=uuid4(),
        model_version_id=uuid4(),
        name="gpt-4o",
        provider="openai",
        version_label="v1",
        cost_per_1k_tokens="0.005",  # type: ignore[arg-type]
    )


def _builder(*, max_retries: int = 1, timeout_seconds: float = 5.0) -> WorkflowGraphBuilder:
    return WorkflowGraphBuilder(
        circuit_breaker=CircuitBreaker(failure_threshold=100, cooldown_seconds=60),
        max_retries=max_retries,
        timeout_seconds=timeout_seconds,
    )


async def test_full_linear_pipeline_produces_completed_metadata() -> None:
    graph = _builder().build(
        NodeDependencies(
            retrieve_context=_fake_retrieve_context,
            resolve_active_model=_fake_resolve_active_model,
        )
    )

    final_state = await graph.ainvoke(
        _seed_state(), config={"configurable": {"thread_id": str(uuid4())}}
    )

    metadata = final_state["metadata"]
    assert metadata["status"] == "completed"
    assert metadata["error_count"] == 0
    assert metadata["citation_count"] == 1
    assert metadata["selected_model"]["name"] == "gpt-4o"
    assert final_state["completed_nodes"][0] == "question_received"
    assert final_state["completed_nodes"][-1] == "final_formatter"
    # Every one of the 13 nodes ran on the normal linear path.
    assert len(final_state["completed_nodes"]) == 13


async def test_astream_yields_one_update_per_completed_node() -> None:
    graph = _builder().build(
        NodeDependencies(
            retrieve_context=_fake_retrieve_context,
            resolve_active_model=_fake_resolve_active_model,
        )
    )

    seen_nodes: list[str] = []
    async for update in graph.astream(
        _seed_state(),
        config={"configurable": {"thread_id": str(uuid4())}},
        stream_mode="updates",
    ):
        seen_nodes.extend(update.keys())

    assert seen_nodes == [
        "question_received",
        "question_classification",
        "query_expansion",
        "metadata_filtering",
        "hybrid_retrieval",
        "re_ranking",
        "context_compression",
        "prompt_builder",
        "llm_router",
        "response_validation",
        "citation_assembly",
        "diagram_decision",
        "final_formatter",
    ]


async def test_hybrid_retrieval_failure_takes_the_early_exit_edge_to_final_formatter() -> None:
    async def failing_retrieve_context(request: RetrieveContextRequest) -> RetrieveContextResponse:
        raise RuntimeError("qdrant unreachable")

    graph = _builder(max_retries=1, timeout_seconds=5.0).build(
        NodeDependencies(
            retrieve_context=failing_retrieve_context,
            resolve_active_model=_fake_resolve_active_model,
        )
    )

    final_state = await graph.ainvoke(
        _seed_state(), config={"configurable": {"thread_id": str(uuid4())}}
    )

    # The early-exit edge skips re_ranking/context_compression/prompt_builder/
    # llm_router/response_validation/citation_assembly/diagram_decision.
    assert "re_ranking" not in final_state["completed_nodes"]
    assert "llm_router" not in final_state["completed_nodes"]
    assert final_state["completed_nodes"] == [
        "question_received",
        "question_classification",
        "query_expansion",
        "metadata_filtering",
        "final_formatter",
    ]

    metadata = final_state["metadata"]
    assert metadata["status"] == "degraded"
    assert metadata["error_count"] == 1
    assert final_state["errors"][0]["node"] == "hybrid_retrieval"
    assert "qdrant unreachable" in final_state["errors"][0]["message"]


async def test_hybrid_retrieval_failure_does_not_crash_the_run() -> None:
    """The whole point of the Node Factory + conditional edge combo: a
    downstream dependency outage degrades the execution instead of
    raising out of `ainvoke`."""

    async def always_times_out(request: RetrieveContextRequest) -> RetrieveContextResponse:
        raise TimeoutError

    graph = _builder(max_retries=1, timeout_seconds=5.0).build(
        NodeDependencies(
            retrieve_context=always_times_out,
            resolve_active_model=_fake_resolve_active_model,
        )
    )

    final_state = await graph.ainvoke(
        _seed_state(), config={"configurable": {"thread_id": str(uuid4())}}
    )

    assert final_state["metadata"]["status"] == "degraded"
