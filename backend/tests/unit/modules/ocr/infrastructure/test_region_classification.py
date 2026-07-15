"""Unit tests for the heuristic region-type classifier."""

from app.modules.ocr.domain.enums import RegionType
from app.modules.ocr.infrastructure.region_classification import classify_region_type


def test_empty_text_classified_as_paragraph() -> None:
    assert classify_region_type("") == RegionType.PARAGRAPH
    assert classify_region_type("   ") == RegionType.PARAGRAPH


def test_high_symbol_density_classified_as_equation() -> None:
    assert classify_region_type("x^2 + y^2 = z^2") == RegionType.EQUATION
    assert classify_region_type("a=b+c-d/e") == RegionType.EQUATION


def test_short_all_caps_text_classified_as_heading() -> None:
    assert classify_region_type("CHAPTER ONE") == RegionType.HEADING


def test_short_text_without_terminal_punctuation_classified_as_heading() -> None:
    assert classify_region_type("Introduction to Algebra") == RegionType.HEADING


def test_long_sentence_classified_as_paragraph() -> None:
    text = (
        "This is a long paragraph of ordinary text that ends with a full "
        "stop, and should therefore be classified as body text."
    )
    assert classify_region_type(text) == RegionType.PARAGRAPH
