"""Workflow Builder — constructs the compiled `StateGraph[WorkflowState]`
for the 13-node linear pipeline (design explanation §1/§2), wiring:

- the canonical linear edges from `domain.constants.NODE_ORDER`
- a conditional early-exit edge: `HYBRID_RETRIEVAL` -> `FINAL_FORMATTER`
  directly, skipping `RE_RANKING`/`CONTEXT_COMPRESSION`/`PROMPT_BUILDER`/
  `LLM_ROUTER`/`RESPONSE_VALIDATION`/`CITATION_ASSEMBLY`/
  `DIAGRAM_DECISION`, whenever `hybrid_retrieval` recorded a failure in
  `state["errors"]` — producing a `DEGRADED` execution instead of
  crashing the whole run (Fallback strategy, design explanation §5).

Every node is wrapped via `node_factory.build_node` (retry + timeout +
circuit breaker + metrics) before it's added to the graph — raw node
functions in `infrastructure.nodes` never see retry/timeout logic.
"""

from langgraph.graph import END, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.infrastructure.resilience.circuit_breaker import CircuitBreaker
from app.modules.workflow.domain.constants import NODE_ORDER
from app.modules.workflow.domain.enums import NodeName
from app.modules.workflow.domain.state import WorkflowState
from app.modules.workflow.infrastructure.node_factory import build_node
from app.modules.workflow.infrastructure.node_registry import NodeDependencies, build_node_registry

CompiledWorkflowGraph = CompiledStateGraph[WorkflowState, None, WorkflowState, WorkflowState]


def _hybrid_retrieval_failed(state: WorkflowState) -> str:
    errors = state.get("errors", [])
    if any(error.get("node") == NodeName.HYBRID_RETRIEVAL.value for error in errors):
        return NodeName.FINAL_FORMATTER.value
    return NodeName.RE_RANKING.value


class WorkflowGraphBuilder:
    def __init__(
        self,
        *,
        circuit_breaker: CircuitBreaker,
        max_retries: int,
        timeout_seconds: float,
    ) -> None:
        self._circuit_breaker = circuit_breaker
        self._max_retries = max_retries
        self._timeout_seconds = timeout_seconds

    def build(self, deps: NodeDependencies) -> CompiledWorkflowGraph:
        raw_nodes = build_node_registry(deps)
        graph: StateGraph[WorkflowState, None, WorkflowState, WorkflowState] = StateGraph(
            WorkflowState
        )

        for node_name in NODE_ORDER:
            wrapped = build_node(
                node_name.value,
                raw_nodes[node_name],
                circuit_breaker=self._circuit_breaker,
                max_retries=self._max_retries,
                timeout_seconds=self._timeout_seconds,
            )
            # LangGraph's `add_node` overload resolution doesn't cleanly
            # match a `Callable[[WorkflowState], Awaitable[dict]]` bound
            # to a variable against its `_Node[NodeInputT]` protocol for a
            # `total=False` TypedDict state — a known typing friction with
            # the library's overload set, not a real type error (verified
            # correct at runtime: the compiled graph executes and merges
            # state exactly as expected, see the module's integration
            # test). Scoped to this one call site, mirroring
            # CODING_STANDARDS.md §10's precedent for third-party SDK
            # typing gaps (e.g. the `aioboto3` override below).
            graph.add_node(node_name.value, wrapped)  # type: ignore[call-overload]

        graph.set_entry_point(NodeName.QUESTION_RECEIVED.value)

        for current, following in zip(NODE_ORDER, NODE_ORDER[1:], strict=False):
            if current is NodeName.HYBRID_RETRIEVAL:
                continue
            graph.add_edge(current.value, following.value)

        graph.add_conditional_edges(
            NodeName.HYBRID_RETRIEVAL.value,
            _hybrid_retrieval_failed,
            {
                NodeName.RE_RANKING.value: NodeName.RE_RANKING.value,
                NodeName.FINAL_FORMATTER.value: NodeName.FINAL_FORMATTER.value,
            },
        )

        graph.add_edge(NodeName.FINAL_FORMATTER.value, END)

        return graph.compile()
