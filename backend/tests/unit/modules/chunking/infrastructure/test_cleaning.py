"""Unit tests for content cleaning (`app.modules.chunking.infrastructure.
detection.cleaning`)."""

from app.modules.chunking.infrastructure.detection.cleaning import (
    clean_regions,
    is_reference_entry,
    is_reference_heading,
    normalize_unicode,
)
from app.modules.chunking.infrastructure.detection.inputs import RegionInput


def _region(*, page: int, text: str, region_type: str = "paragraph", order: int = 0) -> RegionInput:
    return RegionInput(
        page_number=page,
        region_type=region_type,
        text=text,
        reading_order=order,
        engine_used="tesseract",
    )


def test_normalize_unicode_folds_compatibility_characters() -> None:
    assert normalize_unicode("Ⅰ") == "I"  # ROMAN NUMERAL ONE -> "I"


def test_clean_regions_strips_repeated_header_and_footer() -> None:
    regions = [
        _region(page=1, text="Study Matrix Textbook", order=0),
        _region(page=1, text="Chapter 1 body text.", order=1),
        _region(page=1, text="Page 1", order=2),
        _region(page=2, text="Study Matrix Textbook", order=0),
        _region(page=2, text="More body text.", order=1),
        _region(page=2, text="Page 2", order=2),
    ]

    cleaned = clean_regions(regions)

    texts = [r.text for r in cleaned]
    assert "Study Matrix Textbook" not in texts
    assert "Page 1" not in texts
    assert "Page 2" not in texts
    assert "Chapter 1 body text." in texts
    assert "More body text." in texts


def test_clean_regions_leaves_content_untouched_with_a_single_page() -> None:
    regions = [_region(page=1, text="Solo page heading", region_type="heading")]
    cleaned = clean_regions(regions)
    assert [r.text for r in cleaned] == ["Solo page heading"]


def test_clean_regions_drops_table_of_contents_block() -> None:
    regions = [
        _region(page=1, text="Table of Contents", region_type="heading", order=0),
        _region(page=1, text="1. Introduction .... 3", order=1),
        _region(page=1, text="2. Algebra .... 10", order=2),
        _region(page=1, text="Introduction", region_type="heading", order=3),
        _region(page=1, text="Real body content starts here.", order=4),
    ]

    cleaned = clean_regions(regions)

    texts = [r.text for r in cleaned]
    assert "1. Introduction .... 3" not in texts
    assert "2. Algebra .... 10" not in texts
    assert "Real body content starts here." in texts


def test_is_reference_entry_matches_numbered_and_bracketed_citations() -> None:
    assert is_reference_entry("[1] Some Author, A Book, 2020.")
    assert is_reference_entry("2. Smith, J., Another Paper, 2019.")
    assert not is_reference_entry("Just a normal sentence.")


def test_is_reference_heading_matches_references_and_bibliography() -> None:
    assert is_reference_heading("References")
    assert is_reference_heading("bibliography")
    assert not is_reference_heading("Chapter 5")
