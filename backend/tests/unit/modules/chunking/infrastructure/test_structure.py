"""Unit tests for structure detection (`app.modules.chunking.
infrastructure.detection.structure`)."""

from app.modules.chunking.domain.enums import ChunkType
from app.modules.chunking.infrastructure.detection.inputs import RegionInput
from app.modules.chunking.infrastructure.detection.structure import (
    classify_chunk_type,
    detect_structure,
    estimate_heading_level,
)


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


def test_classify_chunk_type_passes_through_ocr_classified_types() -> None:
    assert classify_chunk_type(_region(text="E=mc^2", region_type="equation")) == ChunkType.FORMULA
    assert classify_chunk_type(_region(text="| a | b |", region_type="table")) == ChunkType.TABLE
    assert (
        classify_chunk_type(_region(text="see figure", region_type="figure"))
        == ChunkType.DIAGRAM_REFERENCE
    )
    assert (
        classify_chunk_type(_region(text="Chapter 1", region_type="heading")) == ChunkType.HEADING
    )


def test_classify_chunk_type_detects_code_block_in_paragraph_text() -> None:
    text = "def solve(x):\n    return x * 2\n"
    assert classify_chunk_type(_region(text=text)) == ChunkType.CODE_BLOCK


def test_classify_chunk_type_detects_list_in_paragraph_text() -> None:
    text = "- item one\n- item two\n- item three"
    assert classify_chunk_type(_region(text=text)) == ChunkType.LIST


def test_classify_chunk_type_defaults_to_paragraph() -> None:
    assert classify_chunk_type(_region(text="Just an ordinary sentence.")) == ChunkType.PARAGRAPH


def test_estimate_heading_level_uses_numbering_depth() -> None:
    assert estimate_heading_level(_region(text="1", region_type="heading")) == 1
    assert estimate_heading_level(_region(text="1.2", region_type="heading")) == 2
    assert estimate_heading_level(_region(text="1.2.3 Subtopic", region_type="heading")) == 3


def test_estimate_heading_level_treats_short_all_caps_as_level_one() -> None:
    assert estimate_heading_level(_region(text="ALGEBRA", region_type="heading")) == 1


def test_detect_structure_tracks_chapter_section_topic_stack() -> None:
    regions = [
        _region(text="CHAPTER 1", region_type="heading", order=0),
        _region(text="1.1 Linear Equations", region_type="heading", order=1),
        _region(text="Body text under section 1.1.", order=2),
        _region(text="1.1.1 Worked Example", region_type="heading", order=3),
        _region(text="Body text under the worked example.", order=4),
    ]

    structured = detect_structure(regions)

    body_under_section = structured[2]
    assert body_under_section.chapter == "CHAPTER 1"
    assert body_under_section.section == "1.1 Linear Equations"
    assert body_under_section.topic is None

    body_under_topic = structured[4]
    assert body_under_topic.chapter == "CHAPTER 1"
    assert body_under_topic.section == "1.1 Linear Equations"
    assert body_under_topic.topic == "1.1.1 Worked Example"


def test_detect_structure_flags_references_block() -> None:
    regions = [
        _region(text="Body text.", order=0),
        _region(text="References", region_type="heading", order=1),
        _region(text="[1] Some Author, A Book, 2020.", order=2),
    ]

    structured = detect_structure(regions)

    assert structured[0].is_reference is False
    assert structured[2].is_reference is True
