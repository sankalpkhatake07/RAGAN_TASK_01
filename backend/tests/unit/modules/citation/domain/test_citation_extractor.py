"""Unit tests for `extract_citations`."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from app.modules.citation.domain.citation_extractor import extract_citations


@dataclass(frozen=True, slots=True)
class _Block:
    content: str
    chunk_ids: list[UUID]
    score: float
    chapter: str | None
    section: str | None


def test_extract_citations_produces_one_citation_per_chunk_id() -> None:
    chunk_a, chunk_b = uuid4(), uuid4()
    block = _Block(
        content="A derivative measures rate of change.",
        chunk_ids=[chunk_a, chunk_b],
        score=0.8,
        chapter="Calculus",
        section="Derivatives",
    )
    citations = extract_citations([block])
    assert {c.chunk_id for c in citations} == {chunk_a, chunk_b}
    assert all(c.confidence == 0.8 for c in citations)
    assert all(c.chapter == "Calculus" for c in citations)


def test_extract_citations_clamps_out_of_range_score() -> None:
    block = _Block(content="x", chunk_ids=[uuid4()], score=1.5, chapter=None, section=None)
    citations = extract_citations([block])
    assert citations[0].confidence == 1.0


def test_extract_citations_truncates_long_excerpt() -> None:
    block = _Block(content="x" * 1000, chunk_ids=[uuid4()], score=0.5, chapter=None, section=None)
    citations = extract_citations([block])
    assert len(citations[0].excerpt) == 500
