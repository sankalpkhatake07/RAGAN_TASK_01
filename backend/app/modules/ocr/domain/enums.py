"""OCR module enums."""

from enum import StrEnum


class RegionType(StrEnum):
    """Classification of a single detected content region within a page
    (`OCR_DESIGN.md` §4/§8)."""

    PRINTED_TEXT = "printed_text"
    HANDWRITING = "handwriting"
    EQUATION = "equation"
    TABLE = "table"
    DIAGRAM = "diagram"
    FIGURE = "figure"
    HEADING = "heading"
    PARAGRAPH = "paragraph"


class OCREngine(StrEnum):
    """A registered OCR engine (`OCR_DESIGN.md` §12/§13)."""

    PADDLEOCR = "paddleocr"
    EASYOCR = "easyocr"
    TESSERACT = "tesseract"


class SourceFileType(StrEnum):
    """Supported OCR input formats."""

    PDF = "pdf"
    PNG = "png"
    JPEG = "jpeg"
    WEBP = "webp"
    BMP = "bmp"
    TIFF = "tiff"


class AuditAction(StrEnum):
    """Every auditable OCR action (SECURITY.md §7), mirroring
    `app.modules.identity.domain.enums.AuditAction`'s stable, append-only
    convention — a value is never renamed or removed once shipped."""

    JOB_SUBMITTED = "ocr.job_submitted"
    JOB_CANCELLED = "ocr.job_cancelled"
    JOB_RETRIED = "ocr.job_retried"
    JOB_DELETED = "ocr.job_deleted"
    MALWARE_DETECTED = "ocr.malware_detected"
