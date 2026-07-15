"""Unit tests for the chunking algorithms (`app.modules.chunking.
infrastructure.chunkers`)."""

from app.modules.chunking.domain.enums import ChunkingStrategy, ChunkType
from app.modules.chunking.infrastructure.chunkers.engine import (
    derive_parent_child_pairs,
    run_chunking_strategy,
)
from app.modules.chunking.infrastructure.chunkers.recursive import recursive_chunk
from app.modules.chunking.infrastructure.chunkers.semantic import semantic_chunk
from app.modules.chunking.infrastructure.chunkers.sliding_window import sliding_window_chunk
from app.modules.chunking.infrastructure.chunkers.text_splitting import split_text_recursive
from app.modules.chunking.infrastructure.detection.inputs import RegionInput
from app.modules.chunking.infrastructure.detection.structure import detect_structure


def _region(
    *, text: str, region_type: str = "paragraph", page: int = 1, order: int = 0
) -> RegionInput:
    return RegionInput(
        page_number=page,
        region_type=region_type,
        text=text,
        reading_order=order,
        engine_used="tesseract",
    )


def test_split_text_recursive_respects_max_characters() -> None:
    text = ("Sentence one. " * 20).strip()
    pieces = split_text_recursive(text, 60)
    assert all(len(piece) <= 60 for piece in pieces)
    assert sum(piece.count("Sentence one") for piece in pieces) == 20


def test_split_text_recursive_hard_splits_when_no_separator_exists() -> None:
    text = "x" * 50
    pieces = split_text_recursive(text, 10)
    assert pieces == ["x" * 10] * 5


def test_recursive_chunk_packs_paragraphs_up_to_max_characters() -> None:
    regions = detect_structure(
        [
            _region(text="Short first sentence.", order=0),
            _region(text="Short second sentence.", order=1),
        ]
    )

    drafts = recursive_chunk(regions, max_characters=1000)

    assert len(drafts) == 1
    assert "Short first sentence." in drafts[0].content
    assert "Short second sentence." in drafts[0].content


def test_recursive_chunk_never_splits_atomic_regions() -> None:
    formula_text = "E = mc^2 " * 5
    regions = detect_structure(
        [
            _region(text="Intro paragraph.", order=0),
            _region(text=formula_text, region_type="equation", order=1),
            _region(text="Outro paragraph.", order=2),
        ]
    )

    drafts = recursive_chunk(regions, max_characters=1000)

    formula_drafts = [d for d in drafts if d.chunk_type == ChunkType.FORMULA]
    assert len(formula_drafts) == 1
    assert formula_drafts[0].content.strip() == formula_text.strip()


def test_recursive_chunk_splits_a_single_oversized_region() -> None:
    long_text = ("This is one long paragraph. " * 30).strip()
    regions = detect_structure([_region(text=long_text, order=0)])

    drafts = recursive_chunk(regions, max_characters=100)

    assert len(drafts) > 1
    assert all(len(d.content) <= 100 for d in drafts)


def test_recursive_chunk_flushes_at_heading_boundaries() -> None:
    regions = detect_structure(
        [
            _region(text="Intro body.", order=0),
            _region(text="Section Two", region_type="heading", order=1),
            _region(text="Second body.", order=2),
        ]
    )

    drafts = recursive_chunk(regions, max_characters=1000)

    assert [d.chunk_type for d in drafts] == [
        ChunkType.PARAGRAPH,
        ChunkType.HEADING,
        ChunkType.PARAGRAPH,
    ]


def test_sliding_window_chunk_produces_overlapping_windows() -> None:
    long_text = ("Sliding window content sentence. " * 20).strip()
    regions = detect_structure([_region(text=long_text, order=0)])

    drafts = sliding_window_chunk(regions, max_characters=100, overlap_ratio=0.25)

    assert len(drafts) > 1
    assert all(len(d.content) <= 100 for d in drafts)


def test_sliding_window_chunk_still_isolates_atomic_regions() -> None:
    regions = detect_structure(
        [
            _region(text="Body before table.", order=0),
            _region(text="| a | b |", region_type="table", order=1),
            _region(text="Body after table.", order=2),
        ]
    )

    drafts = sliding_window_chunk(regions, max_characters=1000)

    table_drafts = [d for d in drafts if d.chunk_type == ChunkType.TABLE]
    assert len(table_drafts) == 1
    assert table_drafts[0].content == "| a | b |"


def test_semantic_chunk_flushes_on_topic_boundary_even_under_size_limit() -> None:
    regions = detect_structure(
        [
            _region(text="1.1 First Topic", region_type="heading", order=0),
            _region(text="Short body one.", order=1),
            _region(text="1.2 Second Topic", region_type="heading", order=2),
            _region(text="Short body two.", order=3),
        ]
    )

    drafts = semantic_chunk(regions, max_characters=10_000)

    body_drafts = [d for d in drafts if d.chunk_type == ChunkType.PARAGRAPH]
    assert len(body_drafts) == 2
    assert body_drafts[0].content != body_drafts[1].content


def test_run_chunking_strategy_dispatches_by_strategy() -> None:
    regions = detect_structure([_region(text="Just some body text.", order=0)])

    for strategy in ChunkingStrategy:
        drafts = run_chunking_strategy(strategy, regions, max_characters=1000)
        assert len(drafts) >= 1


def test_derive_parent_child_pairs_links_heading_to_following_drafts() -> None:
    regions = detect_structure(
        [
            _region(text="Section A", region_type="heading", order=0),
            _region(text="Body under section A.", order=1),
        ]
    )
    drafts = recursive_chunk(regions, max_characters=1000)

    pairs = derive_parent_child_pairs(drafts)

    assert pairs == [(0, 1)]
