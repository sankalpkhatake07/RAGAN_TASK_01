"""Node Registry — maps `NodeName` to the raw (unwrapped) node function
each request-scoped set of dependencies produces. `WorkflowGraphBuilder`
wraps every entry with `node_factory.build_node` before registering it
with the `StateGraph`; nothing here has retry/timeout/circuit-breaker
concerns.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.modules.ai_platform.application.dtos import ResolveActiveModelRequest, ResolvedModel
from app.modules.retrieval.application.dtos import RetrieveContextRequest, RetrieveContextResponse
from app.modules.workflow.domain.enums import NodeName
from app.modules.workflow.infrastructure.node_factory import RawNodeFn
from app.modules.workflow.infrastructure.nodes.citation_assembly import citation_assembly_node
from app.modules.workflow.infrastructure.nodes.context_compression import context_compression_node
from app.modules.workflow.infrastructure.nodes.diagram_decision import diagram_decision_node
from app.modules.workflow.infrastructure.nodes.final_formatter import final_formatter_node
from app.modules.workflow.infrastructure.nodes.hybrid_retrieval import make_hybrid_retrieval_node
from app.modules.workflow.infrastructure.nodes.llm_router import make_llm_router_node
from app.modules.workflow.infrastructure.nodes.metadata_filtering import metadata_filtering_node
from app.modules.workflow.infrastructure.nodes.prompt_builder import prompt_builder_node
from app.modules.workflow.infrastructure.nodes.query_expansion import query_expansion_node
from app.modules.workflow.infrastructure.nodes.question_classification import (
    question_classification_node,
)
from app.modules.workflow.infrastructure.nodes.question_received import question_received_node
from app.modules.workflow.infrastructure.nodes.re_ranking import re_ranking_node
from app.modules.workflow.infrastructure.nodes.response_validation import response_validation_node


@dataclass(slots=True, frozen=True)
class NodeDependencies:
    """The two cross-module use-case calls the graph's nodes need,
    supplied per-request by `app.modules.workflow.api.dependencies`."""

    retrieve_context: Callable[[RetrieveContextRequest], Awaitable[RetrieveContextResponse]]
    resolve_active_model: Callable[[ResolveActiveModelRequest], Awaitable[ResolvedModel]]


def build_node_registry(deps: NodeDependencies) -> dict[NodeName, RawNodeFn]:
    """The raw (un-wrapped) node function for every `NodeName` — the
    single source of truth `WorkflowGraphBuilder` iterates over."""

    return {
        NodeName.QUESTION_RECEIVED: question_received_node,
        NodeName.QUESTION_CLASSIFICATION: question_classification_node,
        NodeName.QUERY_EXPANSION: query_expansion_node,
        NodeName.METADATA_FILTERING: metadata_filtering_node,
        NodeName.HYBRID_RETRIEVAL: make_hybrid_retrieval_node(deps.retrieve_context),
        NodeName.RE_RANKING: re_ranking_node,
        NodeName.CONTEXT_COMPRESSION: context_compression_node,
        NodeName.PROMPT_BUILDER: prompt_builder_node,
        NodeName.LLM_ROUTER: make_llm_router_node(deps.resolve_active_model),
        NodeName.RESPONSE_VALIDATION: response_validation_node,
        NodeName.CITATION_ASSEMBLY: citation_assembly_node,
        NodeName.DIAGRAM_DECISION: diagram_decision_node,
        NodeName.FINAL_FORMATTER: final_formatter_node,
    }
