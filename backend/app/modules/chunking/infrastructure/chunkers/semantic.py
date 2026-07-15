"""`SemanticChunker` (design explanation §2): structure-boundary-aware
chunking — flushes at chapter/section/topic transitions in addition to
`RecursiveChunker`'s size limit. Deliberately NOT embedding-similarity
clustering (out of this milestone's scope, since no embeddings exist
yet) — "semantic" here means "respects the document's own semantic
structure boundaries," per the design explanation's scoping note.
"""

from app.modules.chunking.domain.constants import DEFAULT_MAX_CHUNK_CHARACTERS
from app.modules.chunking.infrastructure.chunkers.common import (
    is_standalone,
    merge_regions,
    merge_undersized_trailing,
    piece_to_draft,
    region_to_draft,
)
from app.modules.chunking.infrastructure.chunkers.draft import ChunkDraft
from app.modules.chunking.infrastructure.chunkers.text_splitting import split_text_recursive
from app.modules.chunking.infrastructure.detection.structure import StructuredRegion


def _boundary_key(structured: StructuredRegion) -> tuple[str | None, str | None, str | None]:
    return (structured.chapter, structured.section, structured.topic)


def semantic_chunk(
    regions: list[StructuredRegion],
    *,
    max_characters: int = DEFAULT_MAX_CHUNK_CHARACTERS,
) -> list[ChunkDraft]:
    drafts: list[ChunkDraft] = []
    buffer: list[StructuredRegion] = []
    buffer_length = 0
    buffer_key: tuple[str | None, str | None, str | None] | None = None

    def flush() -> None:
        nonlocal buffer, buffer_length, buffer_key
        if buffer:
            drafts.append(merge_regions(buffer))
        buffer = []
        buffer_length = 0
        buffer_key = None

    for structured in regions:
        if is_standalone(structured):
            flush()
            drafts.append(region_to_draft(structured))
            continue

        region_length = len(structured.region.text)
        key = _boundary_key(structured)

        if region_length > max_characters:
            flush()
            for piece in split_text_recursive(structured.region.text, max_characters):
                drafts.append(piece_to_draft(piece, structured))
            continue

        if buffer and (buffer_key != key or buffer_length + region_length > max_characters):
            flush()

        buffer.append(structured)
        buffer_length += region_length
        buffer_key = key

    flush()
    return merge_undersized_trailing(drafts)
