"""Structure detection (design explanation §1/§4): section/chapter/topic
tracking and formula/table/diagram/code-block/list/paragraph
classification.

Built on top of OCR's own already-classified `RegionInput.region_type`
(`OCR_DESIGN.md` §4/§8) rather than re-deriving structure from scratch via
blind text regex — equation/table/diagram/figure/heading regions are
trusted as OCR classified them; only `paragraph`-type regions are further
refined into `CODE_BLOCK` / `LIST` here, since OCR has no such categories.
"""

import re
from dataclasses import dataclass

from app.modules.chunking.domain.enums import ChunkType
from app.modules.chunking.infrastructure.detection.cleaning import (
    is_reference_entry,
    is_reference_heading,
)
from app.modules.chunking.infrastructure.detection.inputs import RegionInput

_REGION_TYPE_TO_CHUNK_TYPE: dict[str, ChunkType] = {
    "equation": ChunkType.FORMULA,
    "table": ChunkType.TABLE,
    "diagram": ChunkType.DIAGRAM_REFERENCE,
    "figure": ChunkType.DIAGRAM_REFERENCE,
    "heading": ChunkType.HEADING,
    "paragraph": ChunkType.PARAGRAPH,
    "printed_text": ChunkType.PARAGRAPH,
    "handwriting": ChunkType.PARAGRAPH,
}

_CODE_BLOCK_HINT_PATTERN = re.compile(
    r"^\s*(def |class |import |function\s*\(|#include|\breturn\b.*;\s*$)", re.MULTILINE
)
_LIST_ITEM_PATTERN = re.compile(r"^\s*([-*•]|\d+[.)])\s+", re.MULTILINE)
_NUMBERING_PATTERN = re.compile(r"^(\d+(\.\d+)*)")


def classify_chunk_type(region: RegionInput) -> ChunkType:
    """Map an OCR region straight through for already-distinguished
    types; only `paragraph`/`printed_text`/`handwriting` regions get
    further text-based refinement into `CODE_BLOCK` / `LIST`."""

    base = _REGION_TYPE_TO_CHUNK_TYPE.get(region.region_type, ChunkType.PARAGRAPH)
    if base is not ChunkType.PARAGRAPH:
        return base

    lines = [line for line in region.text.splitlines() if line.strip()]
    if not lines:
        return base

    if _CODE_BLOCK_HINT_PATTERN.search(region.text):
        return ChunkType.CODE_BLOCK

    list_line_count = sum(1 for _ in _LIST_ITEM_PATTERN.finditer(region.text))
    if list_line_count >= max(2, len(lines) // 2):
        return ChunkType.LIST

    return base


def estimate_heading_level(region: RegionInput) -> int:
    """OCR gives no font-size signal on `RegionInput`, so heading depth is
    approximated from text shape: numbering depth (`"1.2.3"` -> level 3),
    short ALL-CAPS lines -> level 1 (chapter-like), else level 2
    (section-like)."""

    stripped = region.text.strip()
    numbering_match = _NUMBERING_PATTERN.match(stripped)
    if numbering_match:
        return numbering_match.group(1).count(".") + 1
    if stripped.isupper() and len(stripped) <= 60:
        return 1
    return 2


@dataclass
class _HeadingContext:
    chapter: str | None = None
    section: str | None = None
    topic: str | None = None

    def observe(self, text: str, level: int) -> None:
        stripped = text.strip()
        if level <= 1:
            self.chapter = stripped
            self.section = None
            self.topic = None
        elif level == 2:
            self.section = stripped
            self.topic = None
        else:
            self.topic = stripped


@dataclass(frozen=True, slots=True)
class StructuredRegion:
    """A `RegionInput` enriched with its detected chunk type and the
    chapter/section/topic heading stack active at that point in reading
    order."""

    region: RegionInput
    chunk_type: ChunkType
    heading_level: int | None
    chapter: str | None
    section: str | None
    topic: str | None
    is_reference: bool


def detect_structure(regions: list[RegionInput]) -> list[StructuredRegion]:
    """Walk regions in reading order, tracking a chapter/section/topic
    heading stack and a references-block flag (entered at a References /
    Bibliography heading, never exited — reference lists are always
    trailing content)."""

    context = _HeadingContext()
    in_references = False
    result: list[StructuredRegion] = []

    for region in regions:
        chunk_type = classify_chunk_type(region)
        heading_level: int | None = None

        if chunk_type == ChunkType.HEADING:
            heading_level = estimate_heading_level(region)
            if is_reference_heading(region.text):
                in_references = True
            else:
                context.observe(region.text, heading_level)

        is_reference = in_references or is_reference_entry(region.text)

        result.append(
            StructuredRegion(
                region=region,
                chunk_type=chunk_type,
                heading_level=heading_level,
                chapter=context.chapter,
                section=context.section,
                topic=context.topic,
                is_reference=is_reference,
            )
        )

    return result
