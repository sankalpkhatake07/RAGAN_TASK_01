"""`ChunkDraft` — the chunking algorithms' output shape, before the
application layer assigns `sequence_number`/`document_sequence`, computes
`content_hash`, and estimates tokens/words/characters (kept out of the
algorithm layer since those are cross-cutting concerns applied uniformly
regardless of which algorithm produced the draft).
"""

from dataclasses import dataclass

from app.modules.chunking.domain.enums import ChunkType


@dataclass(frozen=True, slots=True)
class ChunkDraft:
    content: str
    chunk_type: ChunkType
    page_start: int
    page_end: int
    heading_level: int | None
    chapter: str | None
    section: str | None
    topic: str | None
    source_engine: str | None
    is_reference: bool
