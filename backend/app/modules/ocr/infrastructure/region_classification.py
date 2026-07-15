"""Heuristic region-type classification.

A deliberate v1 simplification, not a trained model (flagged in the
Milestone 4 design explanation's Risks section and `OCR_DESIGN.md`):
without a separately-trained content classifier, region typing is
derived from the recognized text's own character composition — a real,
working heuristic, but not the deep-learning classifier `OCR_DESIGN.md`
§4 originally envisioned as a future upgrade.
"""

import re

from app.modules.ocr.domain.enums import RegionType

_MATH_SYMBOL_PATTERN = re.compile(r"[=+\-*/^√∑∫π≤≥≠±÷×]")
_HEADING_MAX_LENGTH = 60


def classify_region_type(text: str) -> RegionType:
    stripped = text.strip()
    if not stripped:
        return RegionType.PARAGRAPH

    symbol_count = len(_MATH_SYMBOL_PATTERN.findall(stripped))
    symbol_density = symbol_count / max(len(stripped), 1)
    if symbol_density > 0.15:
        return RegionType.EQUATION

    if len(stripped) <= _HEADING_MAX_LENGTH and stripped == stripped.upper() and stripped.isalpha():
        return RegionType.HEADING

    if len(stripped) <= _HEADING_MAX_LENGTH and not stripped.endswith((".", "!", "?", ",")):
        return RegionType.HEADING

    return RegionType.PARAGRAPH
