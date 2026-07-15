"""Unit tests for the Response Formatter."""

from uuid import uuid4

from app.modules.answer_generation.domain.entities import AnswerCitation
from app.modules.answer_generation.domain.response_formatter import format_json, format_markdown


def _citation(referenced: bool = True) -> AnswerCitation:
    return AnswerCitation(
        chunk_id=uuid4(),
        excerpt="A derivative measures rate of change.",
        confidence=0.8,
        chapter="Calculus",
        section="Derivatives",
        page_number=None,
        referenced=referenced,
    )


def test_format_markdown_appends_sources_section_for_referenced_citations() -> None:
    result = format_markdown("The answer text.", [_citation(referenced=True)])
    assert result.startswith("The answer text.")
    assert "## Sources" in result
    assert "Calculus / Derivatives" in result


def test_format_markdown_omits_sources_section_when_nothing_referenced() -> None:
    result = format_markdown("The answer text.", [_citation(referenced=False)])
    assert result == "The answer text."


def test_format_json_includes_all_fields() -> None:
    result = format_json(
        answer_text="text",
        citations=[_citation()],
        confidence_score=0.9,
        grounding_score=0.7,
    )
    assert result["answer"] == "text"
    assert result["confidence_score"] == 0.9
    assert result["grounding_score"] == 0.7
    assert len(result["citations"]) == 1
    assert result["citations"][0]["referenced"] is True
