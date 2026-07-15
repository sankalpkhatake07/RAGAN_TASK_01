"""Node 9: LLM Router — *selects* a model version via AI Platform's
Model Registry (Milestone 3/8's `ResolveActiveModelForCapabilityUseCase`)
but never invokes it. Selection only; `Do NOT: Call OpenAI/Claude/Gemini`
is honored by construction — nothing here makes an outbound model call.

A missing active model for the capability is a configuration problem,
not a transient failure the Node Factory's retry loop can fix — this
node catches `NoActiveModelForCapabilityError` itself and degrades
gracefully (`selected_model: None` + an `errors` entry) rather than
letting the factory burn its retry budget on a deterministic error.
"""

from collections.abc import Awaitable, Callable

from app.modules.ai_platform.application.dtos import ResolveActiveModelRequest, ResolvedModel
from app.modules.ai_platform.domain.exceptions import NoActiveModelForCapabilityError
from app.modules.workflow.domain.constants import GENERATION_CAPABILITY_TAG
from app.modules.workflow.domain.state import WorkflowState
from app.modules.workflow.infrastructure.node_factory import RawNodeFn

ResolveActiveModelFn = Callable[[ResolveActiveModelRequest], Awaitable[ResolvedModel]]


def make_llm_router_node(execute: ResolveActiveModelFn) -> RawNodeFn:
    async def llm_router_node(state: WorkflowState) -> dict[str, object]:
        request = ResolveActiveModelRequest(capability_tag=GENERATION_CAPABILITY_TAG)
        try:
            resolved = await execute(request)
        except NoActiveModelForCapabilityError as exc:
            return {
                "selected_model": None,
                "errors": [{"node": "llm_router", "message": str(exc)}],
                "completed_nodes": [*state.get("completed_nodes", []), "llm_router"],
            }

        return {
            "selected_model": {
                "model_id": str(resolved.model_id),
                "model_version_id": str(resolved.model_version_id),
                "name": resolved.name,
                "provider": resolved.provider,
                "version_label": resolved.version_label,
                "cost_per_1k_tokens": str(resolved.cost_per_1k_tokens),
            },
            "completed_nodes": [*state.get("completed_nodes", []), "llm_router"],
        }

    return llm_router_node
