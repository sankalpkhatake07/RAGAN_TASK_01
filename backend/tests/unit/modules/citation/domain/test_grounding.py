"""Unit tests for grounding scoring and reference resolution."""

from uuid import uuid4

from app.modules.citation.domain.entities import Citation
from app.modules.citation.domain.grounding import referenced_citations, score_grounding


def _citation(excerpt: str, confidence: float = 0.5) -> Citation:
    return Citation(chunk_id=uuid4(), excerpt=excerpt, confidence=confidence)


def test_score_grounding_is_zero_for_empty_answer() -> None:
    assert score_grounding("", [_citation("some text")]) == 0.0


def test_score_grounding_is_zero_with_no_citations() -> None:
    assert score_grounding("an answer", []) == 0.0


def test_score_grounding_reflects_token_overlap() -> None:
    citation = _citation("the derivative measures the rate of change of a function")
    score = score_grounding("the derivative measures rate of change", [citation])
    assert score > 0.5


def test_referenced_citations_excludes_unrelated_excerpts() -> None:
    relevant = _citation("photosynthesis converts light energy into chemical energy")
    unrelated = _citation("the mitochondria is the powerhouse of the cell")
    result = referenced_citations(
        "explain how photosynthesis converts light energy", [relevant, unrelated]
    )
    assert relevant in result
    assert unrelated not in result
