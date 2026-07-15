"""Maps retrieved context blocks to `Citation` value objects.

Takes the same shape `retrieval.RetrieveContextUseCase` already returns
(`ContextBlockResult`-like: content, chunk_ids, score, chapter, section)
so `answer_generation` can pass its retrieval result straight through
with no adapter layer — deliberately structural typing (a `Protocol`,
not an import of `retrieval`'s DTO) to keep `citation` free of any
cross-module dependency (CODING_STANDARDS.md §3).
"""

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from app.modules.citation.domain.entities import Citation


class RetrievedBlock(Protocol):
    """Read-only structural shape — `@property` (not plain attribute)
    declarations so frozen dataclasses (e.g. `RetrievedBlockInput`, or
    `retrieval.ContextBlockResult` itself) satisfy this protocol; mypy
    treats a plain attribute declaration on a `Protocol` as read-write,
    which a frozen dataclass's read-only attributes can never satisfy."""

    @property
    def content(self) -> str: ...
    @property
    def chunk_ids(self) -> list[UUID]: ...
    @property
    def score(self) -> float: ...
    @property
    def chapter(self) -> str | None: ...
    @property
    def section(self) -> str | None: ...


def extract_citations(blocks: Sequence[RetrievedBlock]) -> list[Citation]:
    """One `Citation` per chunk referenced by a retrieved block. A block's
    own relevance `score` becomes every one of its citations' initial
    `confidence` — later refined by `grounding.score_grounding` once the
    generated answer text is available."""

    citations: list[Citation] = []
    for block in blocks:
        excerpt = block.content[:500]
        for chunk_id in block.chunk_ids:
            citations.append(
                Citation(
                    chunk_id=chunk_id,
                    excerpt=excerpt,
                    confidence=max(0.0, min(1.0, block.score)),
                    chapter=block.chapter,
                    section=block.section,
                )
            )
    return citations
