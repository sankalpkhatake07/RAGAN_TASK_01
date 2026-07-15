"""Unit tests for `TesseractAdapter`'s pure line-grouping logic — no real
`tesseract` binary invocation (that's covered by an integration test where
the binary is actually available)."""

from decimal import Decimal

from app.modules.ocr.infrastructure.engines.tesseract_adapter import TesseractAdapter


def test_group_into_lines_merges_words_on_the_same_line() -> None:
    data = {
        "text": ["Hello", "World", ""],
        "conf": [95.5, 88.2, -1],
        "block_num": [1, 1, 1],
        "par_num": [1, 1, 1],
        "line_num": [1, 1, 1],
        "left": [10, 60, 0],
        "top": [20, 20, 0],
        "width": [40, 45, 0],
        "height": [15, 15, 0],
    }

    blocks = TesseractAdapter._group_into_lines(data, width=200, height=100)  # noqa: SLF001

    assert len(blocks) == 1
    assert blocks[0].text == "Hello World"
    assert blocks[0].confidence == Decimal("0.9185")
    assert blocks[0].bounding_box == (0.05, 0.2, 0.525, 0.35)


def test_group_into_lines_separates_distinct_lines() -> None:
    data = {
        "text": ["First", "Second"],
        "conf": [90.0, 92.0],
        "block_num": [1, 1],
        "par_num": [1, 1],
        "line_num": [1, 2],
        "left": [10, 10],
        "top": [20, 40],
        "width": [30, 35],
        "height": [15, 15],
    }

    blocks = TesseractAdapter._group_into_lines(data, width=100, height=100)  # noqa: SLF001
    assert len(blocks) == 2
    assert {b.text for b in blocks} == {"First", "Second"}


def test_group_into_lines_skips_empty_and_negative_confidence_words() -> None:
    data = {
        "text": [""],
        "conf": [-1],
        "block_num": [1],
        "par_num": [1],
        "line_num": [1],
        "left": [0],
        "top": [0],
        "width": [0],
        "height": [0],
    }
    blocks = TesseractAdapter._group_into_lines(data, width=100, height=100)  # noqa: SLF001
    assert blocks == []
