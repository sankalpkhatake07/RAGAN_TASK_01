"""Magic-byte file-type detection.

Deliberately dependency-free (no `libmagic`/`python-magic`, avoiding
another system-library install beyond `tesseract-ocr`) — a small, fixed
set of signatures covers every format this milestone supports
(`SECURITY.md` §6: declared `Content-Type` is never trusted alone).
"""

from app.modules.ocr.domain.enums import SourceFileType

_SIGNATURES: list[tuple[bytes, SourceFileType]] = [
    (b"%PDF-", SourceFileType.PDF),
    (b"\x89PNG\r\n\x1a\n", SourceFileType.PNG),
    (b"\xff\xd8\xff", SourceFileType.JPEG),
    (b"BM", SourceFileType.BMP),
    (b"II*\x00", SourceFileType.TIFF),
    (b"MM\x00*", SourceFileType.TIFF),
]


def detect_file_type(content: bytes) -> SourceFileType | None:
    """Return the detected file type from `content`'s magic bytes, or
    `None` if it matches no supported signature."""

    for signature, file_type in _SIGNATURES:
        if content.startswith(signature):
            return file_type

    # WEBP: "RIFF" + 4-byte size + "WEBP", not a fixed-offset prefix match.
    if len(content) >= 12 and content[0:4] == b"RIFF" and content[8:12] == b"WEBP":
        return SourceFileType.WEBP

    return None
