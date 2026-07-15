"""Node 3: Query Expansion — deterministic keyword-augmented rewrite
(no LLM call). Appends the question's own significant keywords back
onto itself; a cheap, real recall-boosting technique (repeated terms
weigh more heavily in both BM25/sparse and lexical-overlap re-ranking)
distinct from LLM-based paraphrase expansion, which is out of scope.
"""

from app.modules.workflow.domain.state import WorkflowState
from app.modules.workflow.infrastructure.text_heuristics import significant_keywords


async def query_expansion_node(state: WorkflowState) -> dict[str, object]:
    question = state.get("question", "")
    keywords = significant_keywords(question)
    expanded = f"{question} {' '.join(keywords)}".strip() if keywords else question
    return {
        "expanded_query": expanded,
        "completed_nodes": [*state.get("completed_nodes", []), "query_expansion"],
    }
