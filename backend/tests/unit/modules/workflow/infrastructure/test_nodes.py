"""Unit tests for each of the 13 raw pipeline node functions
(`app.modules.workflow.infrastructure.nodes`), driven directly against a
plain `dict` cast as `WorkflowState` — the exact shape LangGraph passes
each node at runtime. Retry/timeout/circuit-breaker concerns are the
Node Factory's job (`test_node_factory.py`), not exercised here.
"""

from decimal import Decimal
from typing import cast
from uuid import uuid4

import pytest

from app.modules.ai_platform.application.dtos import ResolveActiveModelRequest, ResolvedModel
from app.modules.ai_platform.domain.exceptions import NoActiveModelForCapabilityError
from app.modules.retrieval.application.dtos import (
    ContextBlockResult,
    RetrieveContextRequest,
    RetrieveContextResponse,
)
from app.modules.workflow.domain.state import WorkflowState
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


def _state(**fields: object) -> WorkflowState:
    return cast("WorkflowState", fields)


# --- question_received ------------------------------------------------


async def test_question_received_strips_whitespace_and_records_completion() -> None:
    result = await question_received_node(_state(question="  What is gravity?  "))

    assert result["question"] == "What is gravity?"
    assert result["completed_nodes"] == ["question_received"]


async def test_question_received_rejects_empty_question() -> None:
    result = await question_received_node(_state(question="   "))

    assert result == {"errors": [{"node": "question_received", "message": "empty question"}]}


async def test_question_received_missing_question_key_is_treated_as_empty() -> None:
    result = await question_received_node(_state())

    assert result["errors"][0]["message"] == "empty question"


# --- question_classification -------------------------------------------


async def test_question_classification_detects_physics_subject_and_explanation_intent() -> None:
    result = await question_classification_node(
        _state(question="Why does force cause acceleration?")
    )

    assert result["classification"] == {"subject": "physics", "intent": "explanation"}
    assert result["completed_nodes"] == ["question_classification"]


async def test_question_classification_returns_none_for_unrecognized_text() -> None:
    result = await question_classification_node(_state(question="Please help me"))

    assert result["classification"] == {"subject": None, "intent": None}


# --- query_expansion -----------------------------------------------------


async def test_query_expansion_appends_significant_keywords() -> None:
    result = await query_expansion_node(_state(question="What is the force of gravity?"))

    assert result["expanded_query"].startswith("What is the force of gravity?")
    assert "force" in result["expanded_query"]
    assert "gravity" in result["expanded_query"]
    assert result["completed_nodes"] == ["query_expansion"]


async def test_query_expansion_falls_back_to_question_when_no_keywords() -> None:
    result = await query_expansion_node(_state(question="is it so"))

    assert result["expanded_query"] == "is it so"


# --- metadata_filtering ---------------------------------------------------


async def test_metadata_filtering_extracts_subject_from_classification() -> None:
    result = await metadata_filtering_node(
        _state(classification={"subject": "physics", "intent": None})
    )

    assert result["retrieval_filters"] == {"subject": "physics"}


async def test_metadata_filtering_produces_empty_filters_without_subject() -> None:
    result = await metadata_filtering_node(
        _state(classification={"subject": None, "intent": "definition"})
    )

    assert result["retrieval_filters"] == {}


async def test_metadata_filtering_handles_missing_classification() -> None:
    result = await metadata_filtering_node(_state())

    assert result["retrieval_filters"] == {}


# --- hybrid_retrieval (factory) -------------------------------------------


async def test_hybrid_retrieval_maps_response_blocks_into_state() -> None:
    chunk_id = uuid4()
    search_query_id = uuid4()

    async def fake_execute(request: RetrieveContextRequest) -> RetrieveContextResponse:
        assert request.query_text == "expanded gravity question"
        assert request.filters.subject == "physics"
        return RetrieveContextResponse(
            search_query_id=search_query_id,
            blocks=[
                ContextBlockResult(
                    content="Gravity pulls objects together.",
                    chunk_ids=[chunk_id],
                    score=0.87,
                    chunk_type="paragraph",
                    chapter="Ch1",
                    section="1.2",
                )
            ],
            confidence_score=0.75,
            total_estimated_tokens=42,
            cache_hit=False,
            latency_ms=10,
        )

    node = make_hybrid_retrieval_node(fake_execute)
    actor_id = uuid4()
    result = await node(
        _state(
            actor_id=str(actor_id),
            tenant_id=None,
            expanded_query="expanded gravity question",
            retrieval_filters={"subject": "physics"},
            completed_nodes=[],
        )
    )

    assert result["confidence"] == 0.75
    assert result["search_query_id"] == str(search_query_id)
    assert result["total_estimated_tokens"] == 42
    assert result["retrieved_chunks"] == [
        {
            "content": "Gravity pulls objects together.",
            "chunk_ids": [str(chunk_id)],
            "score": 0.87,
            "chunk_type": "paragraph",
            "chapter": "Ch1",
            "section": "1.2",
        }
    ]
    assert result["context_blocks"] == result["retrieved_chunks"]
    assert result["completed_nodes"] == ["hybrid_retrieval"]


async def test_hybrid_retrieval_falls_back_to_question_when_no_expanded_query() -> None:
    async def fake_execute(request: RetrieveContextRequest) -> RetrieveContextResponse:
        assert request.query_text == "raw question"
        return RetrieveContextResponse(
            search_query_id=uuid4(),
            blocks=[],
            confidence_score=0.0,
            total_estimated_tokens=0,
            cache_hit=False,
            latency_ms=1,
        )

    node = make_hybrid_retrieval_node(fake_execute)
    result = await node(_state(actor_id=str(uuid4()), question="raw question", completed_nodes=[]))

    assert result["retrieved_chunks"] == []


async def test_hybrid_retrieval_propagates_a_raised_error_for_the_node_factory_to_catch() -> None:
    """The raw node itself does not swallow failures — that is the Node
    Factory's responsibility (`test_node_factory.py`); this asserts the
    raw node genuinely lets the exception through rather than silently
    degrading on its own."""

    async def failing_execute(request: RetrieveContextRequest) -> RetrieveContextResponse:
        raise RuntimeError("qdrant unreachable")

    node = make_hybrid_retrieval_node(failing_execute)

    with pytest.raises(RuntimeError, match="qdrant unreachable"):
        await node(_state(actor_id=str(uuid4()), question="q", completed_nodes=[]))


# --- re_ranking -------------------------------------------------------------


async def test_re_ranking_marks_degraded_below_confidence_gate() -> None:
    result = await re_ranking_node(
        _state(confidence=0.05, retrieved_chunks=[{"content": "x"}], completed_nodes=[])
    )

    assert result["retrieval_degraded"] is True
    assert result["reranked_chunks"] == [{"content": "x"}]


async def test_re_ranking_marks_degraded_when_no_chunks_retrieved() -> None:
    result = await re_ranking_node(_state(confidence=0.9, retrieved_chunks=[], completed_nodes=[]))

    assert result["retrieval_degraded"] is True


async def test_re_ranking_passes_through_when_confidence_and_chunks_are_sufficient() -> None:
    result = await re_ranking_node(
        _state(confidence=0.9, retrieved_chunks=[{"content": "x"}], completed_nodes=[])
    )

    assert result["retrieval_degraded"] is False


# --- context_compression ------------------------------------------------


async def test_context_compression_keeps_at_least_one_block_even_over_budget() -> None:
    huge_block = {"content": "x" * 100_000}
    result = await context_compression_node(
        _state(
            reranked_chunks=[huge_block],
            total_estimated_tokens=10,
            conversation_history=[],
            completed_nodes=[],
        )
    )

    assert result["context_blocks"] == [huge_block]


async def test_context_compression_drops_blocks_once_budget_is_exhausted() -> None:
    blocks = [{"content": "a" * 40}, {"content": "b" * 40}, {"content": "c" * 40}]
    result = await context_compression_node(
        _state(
            reranked_chunks=blocks,
            total_estimated_tokens=320,  # reserved=300 -> remaining=20, each block ~10 tokens
            conversation_history=[],
            completed_nodes=[],
        )
    )

    assert len(result["context_blocks"]) < len(blocks)


# --- prompt_builder -----------------------------------------------------


async def test_prompt_builder_assembles_sectioned_prompt() -> None:
    result = await prompt_builder_node(
        _state(
            context_blocks=[{"content": "Block one."}, {"content": "Block two."}],
            conversation_history=[{"role": "user", "content": "hi"}],
            question="What is gravity?",
            completed_nodes=[],
        )
    )

    prompt = result["prompt"]
    assert prompt["context"] == "Block one.\n\nBlock two."
    assert prompt["history"] == [{"role": "user", "content": "hi"}]
    assert prompt["question"] == "What is gravity?"
    assert "system" in prompt


# --- llm_router (factory) -------------------------------------------------


async def test_llm_router_selects_the_resolved_model() -> None:
    resolved = ResolvedModel(
        model_id=uuid4(),
        model_version_id=uuid4(),
        name="gpt-4o",
        provider="openai",
        version_label="v1",
        cost_per_1k_tokens=Decimal("0.005"),
    )

    async def fake_execute(request: ResolveActiveModelRequest) -> ResolvedModel:
        assert request.capability_tag == "generation"
        return resolved

    node = make_llm_router_node(fake_execute)
    result = await node(_state(completed_nodes=[]))

    assert result["selected_model"] == {
        "model_id": str(resolved.model_id),
        "model_version_id": str(resolved.model_version_id),
        "name": "gpt-4o",
        "provider": "openai",
        "version_label": "v1",
        "cost_per_1k_tokens": "0.005",
    }
    assert result["completed_nodes"] == ["llm_router"]


async def test_llm_router_degrades_gracefully_when_no_active_model() -> None:
    async def fake_execute(request: ResolveActiveModelRequest) -> ResolvedModel:
        raise NoActiveModelForCapabilityError("No active model version found for 'generation'")

    node = make_llm_router_node(fake_execute)
    result = await node(_state(completed_nodes=[]))

    assert result["selected_model"] is None
    assert result["errors"] == [
        {"node": "llm_router", "message": "No active model version found for 'generation'"}
    ]
    assert result["completed_nodes"] == ["llm_router"]


# --- response_validation -----------------------------------------------


async def test_response_validation_is_not_applicable_when_no_llm_response() -> None:
    result = await response_validation_node(_state(llm_response=None, completed_nodes=[]))

    assert result["validation_status"] == "not_applicable"


async def test_response_validation_grounded_when_overlap_meets_threshold() -> None:
    result = await response_validation_node(
        _state(
            llm_response="gravity force acceleration mass",
            context_blocks=[{"content": "gravity force acceleration mass energy"}],
            completed_nodes=[],
        )
    )

    assert result["validation_status"] == "grounded"


async def test_response_validation_ungrounded_when_overlap_below_threshold() -> None:
    result = await response_validation_node(
        _state(
            llm_response="completely unrelated words here now",
            context_blocks=[{"content": "gravity force acceleration"}],
            completed_nodes=[],
        )
    )

    assert result["validation_status"] == "ungrounded"


# --- citation_assembly -----------------------------------------------


async def test_citation_assembly_extracts_structural_fields_from_context_blocks() -> None:
    result = await citation_assembly_node(
        _state(
            context_blocks=[{"chunk_ids": ["a"], "chapter": "Ch1", "section": "1.1", "score": 0.9}],
            completed_nodes=[],
        )
    )

    assert result["citations"] == [
        {"chunk_ids": ["a"], "chapter": "Ch1", "section": "1.1", "score": 0.9}
    ]


async def test_citation_assembly_handles_no_context_blocks() -> None:
    result = await citation_assembly_node(_state(completed_nodes=[]))

    assert result["citations"] == []


# --- diagram_decision -----------------------------------------------


async def test_diagram_decision_triggers_on_diagram_keyword() -> None:
    result = await diagram_decision_node(
        _state(
            question="Can you draw a circuit diagram for this?",
            classification={"subject": "physics", "intent": None},
            completed_nodes=[],
        )
    )

    assert len(result["diagram_requests"]) == 1
    assert result["diagram_requests"][0]["requested"] is True
    assert "diagram" in result["diagram_requests"][0]["trigger_keywords"]
    assert result["diagram_requests"][0]["subject"] == "physics"


async def test_diagram_decision_does_not_trigger_without_keyword() -> None:
    result = await diagram_decision_node(_state(question="What is gravity?", completed_nodes=[]))

    assert result["diagram_requests"] == []


# --- final_formatter -----------------------------------------------


async def test_final_formatter_reports_completed_when_no_errors() -> None:
    result = await final_formatter_node(
        _state(
            errors=[],
            retrieval_degraded=False,
            confidence=0.8,
            citations=[{"a": 1}],
            context_blocks=[{"b": 2}],
            diagram_requests=[],
            selected_model=None,
            validation_status="not_applicable",
            completed_nodes=[],
        )
    )

    metadata = result["metadata"]
    assert metadata["status"] == "completed"
    assert metadata["confidence"] == 0.8
    assert metadata["citation_count"] == 1
    assert metadata["context_block_count"] == 1
    assert metadata["diagram_requested"] is False
    assert metadata["error_count"] == 0


async def test_final_formatter_reports_degraded_when_errors_present() -> None:
    result = await final_formatter_node(
        _state(errors=[{"node": "hybrid_retrieval", "message": "boom"}], completed_nodes=[])
    )

    assert result["metadata"]["status"] == "degraded"
    assert result["metadata"]["error_count"] == 1


async def test_final_formatter_reports_degraded_when_retrieval_degraded_flag_set() -> None:
    result = await final_formatter_node(
        _state(errors=[], retrieval_degraded=True, completed_nodes=[])
    )

    assert result["metadata"]["status"] == "degraded"


async def test_final_formatter_handles_a_mostly_empty_state_from_the_early_exit_edge() -> None:
    """Reached via the hybrid_retrieval-failure early-exit edge, so most
    fields are unset — must not raise a KeyError."""

    result = await final_formatter_node(
        _state(errors=[{"node": "hybrid_retrieval", "message": "timeout"}], completed_nodes=[])
    )

    metadata = result["metadata"]
    assert metadata["status"] == "degraded"
    assert metadata["citation_count"] == 0
    assert metadata["context_block_count"] == 0
    assert metadata["diagram_requested"] is False
    assert metadata["selected_model"] is None
    assert metadata["validation_status"] is None
