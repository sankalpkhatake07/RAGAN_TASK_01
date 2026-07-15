"""Shared helpers between the recursive and sliding-window chunkers:
atomic/standalone-region classification and `StructuredRegion` ->
`ChunkDraft` conversion.
"""

from app.modules.chunking.domain.constants import (
    ATOMIC_CHUNK_TYPES_NEVER_SPLIT,
    MIN_VIABLE_CHUNK_CHARACTERS,
)
from app.modules.chunking.domain.enums import ChunkType
from app.modules.chunking.infrastructure.chunkers.draft import ChunkDraft
from app.modules.chunking.infrastructure.detection.structure import StructuredRegion

STANDALONE_CHUNK_TYPES: frozenset[str] = ATOMIC_CHUNK_TYPES_NEVER_SPLIT | frozenset({"heading"})
"""Region types that are never merged with neighbors: atomic
formula/table/diagram/code blocks (splitting would destroy meaning), and
headings (structurally significant markers, not filler prose)."""


def is_standalone(structured: StructuredRegion) -> bool:
    return structured.chunk_type.value in STANDALONE_CHUNK_TYPES


def region_to_draft(structured: StructuredRegion) -> ChunkDraft:
    region = structured.region
    return ChunkDraft(
        content=region.text.strip(),
        chunk_type=structured.chunk_type,
        page_start=region.page_number,
        page_end=region.page_number,
        heading_level=structured.heading_level,
        chapter=structured.chapter,
        section=structured.section,
        topic=structured.topic,
        source_engine=region.engine_used,
        is_reference=structured.is_reference,
    )


def piece_to_draft(piece: str, structured: StructuredRegion) -> ChunkDraft:
    """Build a draft for one text-split piece of a single oversized
    region, inheriting that region's structural context."""

    region = structured.region
    return ChunkDraft(
        content=piece.strip(),
        chunk_type=structured.chunk_type,
        page_start=region.page_number,
        page_end=region.page_number,
        heading_level=None,
        chapter=structured.chapter,
        section=structured.section,
        topic=structured.topic,
        source_engine=region.engine_used,
        is_reference=structured.is_reference,
    )


def dominant_chunk_type(regions: list[StructuredRegion]) -> ChunkType:
    types = [r.chunk_type for r in regions]
    if ChunkType.LIST in types:
        return ChunkType.LIST
    return ChunkType.PARAGRAPH


def merge_regions(regions: list[StructuredRegion]) -> ChunkDraft:
    content = "\n\n".join(r.region.text.strip() for r in regions if r.region.text.strip())
    pages = [r.region.page_number for r in regions]
    engines = sorted({r.region.engine_used for r in regions if r.region.engine_used})
    anchor = regions[0]
    return ChunkDraft(
        content=content,
        chunk_type=dominant_chunk_type(regions),
        page_start=min(pages),
        page_end=max(pages),
        heading_level=None,
        chapter=anchor.chapter,
        section=anchor.section,
        topic=anchor.topic,
        source_engine=",".join(engines) if engines else None,
        is_reference=any(r.is_reference for r in regions),
    )


def merge_undersized_trailing(drafts: list[ChunkDraft]) -> list[ChunkDraft]:
    """Merge a trailing near-empty draft into its predecessor, as long as
    neither is a standalone (atomic/heading) type."""

    if len(drafts) < 2:
        return drafts

    merged: list[ChunkDraft] = [drafts[0]]
    for draft in drafts[1:]:
        previous = merged[-1]
        both_mergeable = (
            draft.chunk_type.value not in STANDALONE_CHUNK_TYPES
            and previous.chunk_type.value not in STANDALONE_CHUNK_TYPES
        )
        if len(draft.content) < MIN_VIABLE_CHUNK_CHARACTERS and both_mergeable:
            merged[-1] = ChunkDraft(
                content=f"{previous.content}\n\n{draft.content}",
                chunk_type=previous.chunk_type,
                page_start=previous.page_start,
                page_end=max(previous.page_end, draft.page_end),
                heading_level=previous.heading_level,
                chapter=previous.chapter,
                section=previous.section,
                topic=previous.topic,
                source_engine=previous.source_engine,
                is_reference=previous.is_reference or draft.is_reference,
            )
        else:
            merged.append(draft)

    return merged
