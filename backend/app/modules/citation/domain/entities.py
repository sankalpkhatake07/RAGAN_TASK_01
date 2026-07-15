"""Citation Engine domain entities.

`Citation` is a plain, frozen value object — it has no independent
identity or lifecycle of its own (CODING_STANDARDS.md §14's aggregate
boundary judgment, the same one `FlagAssignment`/`PromptVariable`
already applied): it exists only as long as the `Answer` it's attached
to, and `answer_generation` is the module that actually persists it
(embedded on the `answers` row). `citation` itself owns no table and no
repository — a pure domain/application services module, the same role
`workflow.text_heuristics` plays but exposed as a real, reusable,
importable module namespace since two different future consumers
(answer_generation now, a future re-verification job later) both need it.
"""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Citation:
    """One retrieved source backing a generated answer."""

    chunk_id: UUID
    excerpt: str
    confidence: float
    chapter: str | None = None
    section: str | None = None
    page_number: int | None = None
    """Always `None` this milestone — no page number is tracked anywhere
    upstream of citation (`chunking`/OCR never persisted one; see the
    module README for the honest scope note). The field exists now so a
    future page-tracking milestone needs no schema change here."""

    def __post_init__(self) -> None:
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError("confidence must be between 0 and 1")
