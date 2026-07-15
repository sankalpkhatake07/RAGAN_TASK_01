"""`RecursiveChunker` (design explanation §2, primary strategy): greedily
packs consecutive non-standalone regions up to `max_characters`, never
crossing a standalone (atomic/heading) region's boundary, and falls back
to `split_text_recursive` for any single region that alone exceeds
`max_characters`.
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


def recursive_chunk(
    regions: list[StructuredRegion],
    *,
    max_characters: int = DEFAULT_MAX_CHUNK_CHARACTERS,
) -> list[ChunkDraft]:
    drafts: list[ChunkDraft] = []
    buffer: list[StructuredRegion] = []
    buffer_length = 0

    def flush() -> None:
        nonlocal buffer, buffer_length
        if buffer:
            drafts.append(merge_regions(buffer))
        buffer = []
        buffer_length = 0

    for structured in regions:
        if is_standalone(structured):
            flush()
            drafts.append(region_to_draft(structured))
            continue

        region_length = len(structured.region.text)

        if region_length > max_characters:
            flush()
            for piece in split_text_recursive(structured.region.text, max_characters):
                drafts.append(piece_to_draft(piece, structured))
            continue

        if buffer and buffer_length + region_length > max_characters:
            flush()

        buffer.append(structured)
        buffer_length += region_length

    flush()
    return merge_undersized_trailing(drafts)
