"""Content cleaning (design explanation §1): Unicode normalization,
header/footer stripping, page-number-line removal, TOC removal, and
reference-entry *tagging* (not removal — references remain valid,
citable content, just distinguishable from body text).

Operates on `RegionInput`s (already OCR-region-classified — `OCR_DESIGN.md`
§4/§8), not raw flattened text, so header/footer/page-number detection is
a real per-region, per-page comparison rather than blind regex over an
undifferentiated string.
"""

import re
import unicodedata
from collections import Counter

from app.modules.chunking.infrastructure.detection.inputs import RegionInput

_PAGE_NUMBER_PATTERN = re.compile(r"^\s*(page\s+)?\d{1,4}(\s+of\s+\d+)?\s*$", re.IGNORECASE)
_TOC_HEADING_PATTERN = re.compile(r"table\s+of\s+contents", re.IGNORECASE)
_REFERENCE_HEADING_PATTERN = re.compile(r"^(references|bibliography)\s*$", re.IGNORECASE)
_REFERENCE_ENTRY_PATTERN = re.compile(r"^\[\d+\]|^\d+\.\s+[A-Z][a-z]+,")


def normalize_unicode(text: str) -> str:
    return unicodedata.normalize("NFKC", text)


def _group_by_page(regions: list[RegionInput]) -> dict[int, list[RegionInput]]:
    pages: dict[int, list[RegionInput]] = {}
    for region in regions:
        pages.setdefault(region.page_number, []).append(region)
    for page_regions in pages.values():
        page_regions.sort(key=lambda r: r.reading_order)
    return pages


def detect_repeated_header_footer_text(
    regions: list[RegionInput],
) -> tuple[str | None, str | None]:
    """Return `(header_text, footer_text)` if the same first/last-region
    text repeats across at least half of the pages present (minimum 2
    pages) — a real cross-page repetition check, not a single-page
    guess."""

    pages = _group_by_page(regions)
    if len(pages) < 2:
        return None, None

    first_texts = Counter(page[0].text.strip() for page in pages.values() if page)
    last_texts = Counter(page[-1].text.strip() for page in pages.values() if page)

    threshold = max(2, len(pages) // 2)
    header = next(
        (text for text, count in first_texts.items() if count >= threshold and text), None
    )
    footer = next((text for text, count in last_texts.items() if count >= threshold and text), None)
    return header, footer


def clean_regions(regions: list[RegionInput]) -> list[RegionInput]:
    """Unicode-normalize, then strip detected headers/footers, standalone
    page-number lines, and a leading Table-of-Contents block."""

    normalized = [
        RegionInput(
            page_number=r.page_number,
            region_type=r.region_type,
            text=normalize_unicode(r.text),
            reading_order=r.reading_order,
            engine_used=r.engine_used,
        )
        for r in regions
    ]

    header_text, footer_text = detect_repeated_header_footer_text(normalized)

    cleaned: list[RegionInput] = []
    in_toc = False
    for region in normalized:
        stripped = region.text.strip()

        if header_text and stripped == header_text:
            continue
        if footer_text and stripped == footer_text:
            continue
        if _PAGE_NUMBER_PATTERN.match(stripped):
            continue

        if region.region_type == "heading" and _TOC_HEADING_PATTERN.search(stripped):
            in_toc = True
            continue
        if in_toc:
            # A TOC block ends at the next heading (real content resuming);
            # anything before that, while `in_toc`, is the TOC listing
            # itself and is dropped.
            if region.region_type == "heading":
                in_toc = False
            else:
                continue

        cleaned.append(region)

    return cleaned


def is_reference_entry(text: str) -> bool:
    return bool(_REFERENCE_ENTRY_PATTERN.match(text.strip()))


def is_reference_heading(text: str) -> bool:
    return bool(_REFERENCE_HEADING_PATTERN.match(text.strip()))
