"""The chunking module's own view of a source OCR region — decoupled
from `app.modules.ocr`'s exact DTO shape (CODING_STANDARDS.md §16:
distinct representations at each boundary). Mapped once, at the
application-layer boundary, from `OCRJobDetail.regions`.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RegionInput:
    page_number: int
    region_type: str
    """The source `OCRRegion.region_type` value (`OCR_DESIGN.md` §4/§8):
    printed_text | handwriting | equation | table | diagram | figure |
    heading | paragraph."""

    text: str
    reading_order: int
    engine_used: str
