"""Node 4: Metadata Filtering — turns the classification produced by
`question_classification` into `retrieval.application.dtos.
SearchFiltersRequest`-shaped filters the `hybrid_retrieval` node passes
straight through to `RetrieveContextUseCase`. No filter is invented
that classification didn't produce (`subject` only, today) — `chapter`/
`topic`/`grade`/`language` stay `None` until a future milestone extracts
them.
"""

from app.modules.workflow.domain.state import WorkflowState


async def metadata_filtering_node(state: WorkflowState) -> dict[str, object]:
    classification = state.get("classification") or {}
    subject = classification.get("subject")
    filters: dict[str, object] = {"subject": subject} if subject else {}
    return {
        "retrieval_filters": filters,
        "completed_nodes": [*state.get("completed_nodes", []), "metadata_filtering"],
    }
