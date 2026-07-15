"""Response Formatter: Markdown and JSON rendering of a generated
answer plus its citations — pure, deterministic string/dict assembly,
no I/O.
"""

from typing import Any

from app.modules.answer_generation.domain.entities import AnswerCitation


def format_markdown(answer_text: str, citations: list[AnswerCitation]) -> str:
    referenced = [c for c in citations if c.referenced]
    if not referenced:
        return answer_text

    lines = [answer_text, "", "## Sources"]
    for index, citation in enumerate(referenced, start=1):
        location = " / ".join(part for part in (citation.chapter, citation.section) if part)
        location_suffix = f" ({location})" if location else ""
        lines.append(f"{index}. {citation.excerpt}{location_suffix}")
    return "\n".join(lines)


def format_json(
    *,
    answer_text: str,
    citations: list[AnswerCitation],
    confidence_score: float,
    grounding_score: float,
) -> dict[str, Any]:
    return {
        "answer": answer_text,
        "citations": [
            {
                "chunk_id": str(c.chunk_id),
                "excerpt": c.excerpt,
                "confidence": c.confidence,
                "chapter": c.chapter,
                "section": c.section,
                "page_number": c.page_number,
                "referenced": c.referenced,
            }
            for c in citations
        ],
        "confidence_score": confidence_score,
        "grounding_score": grounding_score,
    }
