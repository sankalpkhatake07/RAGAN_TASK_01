"""`SlidingWindowChunker` (design explanation §2, fallback strategy):
fixed-size, overlapping windows over runs of consecutive non-standalone
region text. Standalone (atomic/heading) regions still break a run and
are emitted as their own draft, same as `RecursiveChunker` — sliding
windows never cross those boundaries either.
"""

from app.modules.chunking.domain.constants import (
    DEFAULT_MAX_CHUNK_CHARACTERS,
    DEFAULT_OVERLAP_RATIO,
)
from app.modules.chunking.infrastructure.chunkers.common import (
    dominant_chunk_type,
    is_standalone,
    region_to_draft,
)
from app.modules.chunking.infrastructure.chunkers.draft import ChunkDraft
from app.modules.chunking.infrastructure.detection.structure import StructuredRegion


def sliding_window_chunk(
    regions: list[StructuredRegion],
    *,
    max_characters: int = DEFAULT_MAX_CHUNK_CHARACTERS,
    overlap_ratio: float = DEFAULT_OVERLAP_RATIO,
) -> list[ChunkDraft]:
    drafts: list[ChunkDraft] = []
    run: list[StructuredRegion] = []

    def flush_run() -> None:
        nonlocal run
        if run:
            drafts.extend(_window_run(run, max_characters, overlap_ratio))
        run = []

    for structured in regions:
        if is_standalone(structured):
            flush_run()
            drafts.append(region_to_draft(structured))
        else:
            run.append(structured)

    flush_run()
    return drafts


def _window_run(
    run: list[StructuredRegion], max_characters: int, overlap_ratio: float
) -> list[ChunkDraft]:
    pieces: list[str] = []
    spans: list[tuple[int, int, StructuredRegion]] = []
    cursor = 0

    for structured in run:
        text = structured.region.text.strip()
        if not text:
            continue
        start = cursor
        pieces.append(text)
        cursor += len(text)
        spans.append((start, cursor, structured))
        cursor += 2  # "\n\n" join separator

    full_text = "\n\n".join(pieces)
    if not full_text:
        return []

    step = max(1, int(max_characters * (1 - overlap_ratio)))
    drafts: list[ChunkDraft] = []
    position = 0
    text_length = len(full_text)

    while position < text_length:
        window_text = full_text[position : position + max_characters]
        window_end = position + len(window_text)
        covering = [s for (start, end, s) in spans if end > position and start < window_end]
        if not covering:
            covering = [run[0]]

        drafts.append(_window_to_draft(window_text, covering))

        if window_end >= text_length:
            break
        position += step

    return drafts


def _window_to_draft(window_text: str, covering: list[StructuredRegion]) -> ChunkDraft:
    pages = [s.region.page_number for s in covering]
    engines = sorted({s.region.engine_used for s in covering if s.region.engine_used})
    anchor = covering[0]
    return ChunkDraft(
        content=window_text.strip(),
        chunk_type=dominant_chunk_type(covering),
        page_start=min(pages),
        page_end=max(pages),
        heading_level=None,
        chapter=anchor.chapter,
        section=anchor.section,
        topic=anchor.topic,
        source_engine=",".join(engines) if engines else None,
        is_reference=any(s.is_reference for s in covering),
    )
