"""Chunking-strategy dispatch — the single entry point the application
layer calls, so use cases depend on this module rather than importing
individual chunker implementations directly.
"""

from app.modules.chunking.domain.constants import (
    DEFAULT_MAX_CHUNK_CHARACTERS,
    DEFAULT_OVERLAP_RATIO,
)
from app.modules.chunking.domain.enums import ChunkingStrategy
from app.modules.chunking.infrastructure.chunkers.draft import ChunkDraft
from app.modules.chunking.infrastructure.chunkers.recursive import recursive_chunk
from app.modules.chunking.infrastructure.chunkers.semantic import semantic_chunk
from app.modules.chunking.infrastructure.chunkers.sliding_window import sliding_window_chunk
from app.modules.chunking.infrastructure.detection.structure import StructuredRegion


def run_chunking_strategy(
    strategy: ChunkingStrategy,
    regions: list[StructuredRegion],
    *,
    max_characters: int = DEFAULT_MAX_CHUNK_CHARACTERS,
    overlap_ratio: float = DEFAULT_OVERLAP_RATIO,
) -> list[ChunkDraft]:
    if strategy == ChunkingStrategy.RECURSIVE:
        return recursive_chunk(regions, max_characters=max_characters)
    if strategy == ChunkingStrategy.SLIDING_WINDOW:
        return sliding_window_chunk(
            regions, max_characters=max_characters, overlap_ratio=overlap_ratio
        )
    if strategy == ChunkingStrategy.SEMANTIC:
        return semantic_chunk(regions, max_characters=max_characters)
    raise ValueError(f"Unsupported chunking strategy: {strategy!r}")


def derive_parent_child_pairs(drafts: list[ChunkDraft]) -> list[tuple[int, int]]:
    """The "Parent-Child Chunking" output structure (design explanation
    §2), expressed as a grouping over ordinary leaf drafts rather than a
    fifth algorithm: each `HEADING` draft becomes the parent of every
    following non-heading draft, up to (not including) the next heading
    at or above that heading's level.

    Returns `(parent_index, child_index)` pairs into `drafts`.
    """

    pairs: list[tuple[int, int]] = []
    parent_index: int | None = None

    for index, draft in enumerate(drafts):
        if draft.chunk_type.value == "heading":
            parent_index = index
            continue

        if parent_index is not None:
            pairs.append((parent_index, index))

    return pairs
