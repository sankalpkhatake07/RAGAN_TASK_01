"""Workflow module enums."""

from enum import StrEnum


class NodeName(StrEnum):
    """The thirteen-node linear pipeline (design explanation §1),
    canonical order given by `domain.constants.NODE_ORDER`."""

    QUESTION_RECEIVED = "question_received"
    QUESTION_CLASSIFICATION = "question_classification"
    QUERY_EXPANSION = "query_expansion"
    METADATA_FILTERING = "metadata_filtering"
    HYBRID_RETRIEVAL = "hybrid_retrieval"
    RE_RANKING = "re_ranking"
    CONTEXT_COMPRESSION = "context_compression"
    PROMPT_BUILDER = "prompt_builder"
    LLM_ROUTER = "llm_router"
    RESPONSE_VALIDATION = "response_validation"
    CITATION_ASSEMBLY = "citation_assembly"
    DIAGRAM_DECISION = "diagram_decision"
    FINAL_FORMATTER = "final_formatter"


class StepStatus(StrEnum):
    """Per-node outcome recorded in the Execution Trace
    (`WorkflowExecutionStep.status`)."""

    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class AuditAction(StrEnum):
    """Every auditable workflow action (SECURITY.md §7), mirroring every
    other module's stable, append-only convention."""

    WORKFLOW_EXECUTED = "workflow.executed"
    WORKFLOW_CANCELLED = "workflow.cancelled"
    WORKFLOW_RESUMED = "workflow.resumed"
