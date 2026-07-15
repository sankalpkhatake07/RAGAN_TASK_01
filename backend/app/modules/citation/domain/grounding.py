"""Grounding validation: how well is a generated answer actually
supported by its citations, and which citations does it genuinely draw
on. Real, deterministic, dependency-free lexical-overlap scoring — the
same Jaccard-similarity algorithm `retrieval.LexicalOverlapReRanker`
already uses as its always-available floor — not a second LLM call
(AI_PLATFORM.md §6 distinguishes this "is it grounded" question from the
Prompt/Model Registry's own concerns; a real embedding/LLM-based
grounding check is a documented future upgrade, not required for this
milestone's correctness).
"""

from app.modules.citation.domain.entities import Citation
from app.modules.citation.domain.tokenize import tokenize

_OVERLAP_THRESHOLD = 0.05
"""Minimum Jaccard overlap between the answer text and a citation's
excerpt for that citation to count as actually referenced, not just
retrieved-but-unused. Deliberately low — citation excerpts are truncated
to 500 characters and answers paraphrase rather than quote, so exact
high-overlap matches would under-count real grounding."""


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    intersection = len(a & b)
    union = len(a | b)
    return intersection / union if union else 0.0


def referenced_citations(answer_text: str, citations: list[Citation]) -> list[Citation]:
    """The subset of `citations` whose excerpt has meaningful lexical
    overlap with the answer text — i.e., citations the answer actually
    appears to draw on, not every chunk that was merely retrieved."""

    answer_tokens = tokenize(answer_text)
    return [
        citation
        for citation in citations
        if _jaccard(answer_tokens, tokenize(citation.excerpt)) >= _OVERLAP_THRESHOLD
    ]


def score_grounding(answer_text: str, citations: list[Citation]) -> float:
    """Fraction of the answer's significant tokens that appear in at
    least one citation's excerpt — a per-answer grounding score in
    `[0, 1]`. `0.0` for an empty answer or an answer with no citations at
    all (nothing to ground it), never a null/undefined score."""

    answer_tokens = tokenize(answer_text)
    if not answer_tokens or not citations:
        return 0.0

    covered: set[str] = set()
    for citation in citations:
        covered |= answer_tokens & tokenize(citation.excerpt)

    return len(covered) / len(answer_tokens)
