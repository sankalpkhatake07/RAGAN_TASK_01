"""Unit tests for magic-byte file-type detection."""

from app.modules.ocr.domain.enums import SourceFileType
from app.modules.ocr.infrastructure.file_validation import detect_file_type


def test_detects_pdf() -> None:
    assert detect_file_type(b"%PDF-1.7\n...") == SourceFileType.PDF


def test_detects_png() -> None:
    assert detect_file_type(b"\x89PNG\r\n\x1a\n\x00\x00") == SourceFileType.PNG


def test_detects_jpeg() -> None:
    assert detect_file_type(b"\xff\xd8\xff\xe0\x00\x10JFIF") == SourceFileType.JPEG


def test_detects_bmp() -> None:
    assert detect_file_type(b"BM\x00\x00\x00\x00") == SourceFileType.BMP


def test_detects_tiff_little_endian() -> None:
    assert detect_file_type(b"II*\x00\x08\x00\x00\x00") == SourceFileType.TIFF


def test_detects_tiff_big_endian() -> None:
    assert detect_file_type(b"MM\x00*\x00\x08\x00\x00") == SourceFileType.TIFF


def test_detects_webp() -> None:
    content = b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP" + b"VP8 "
    assert detect_file_type(content) == SourceFileType.WEBP


def test_returns_none_for_unrecognized_content() -> None:
    assert detect_file_type(b"not a real file at all") is None


def test_returns_none_for_empty_content() -> None:
    assert detect_file_type(b"") is None
