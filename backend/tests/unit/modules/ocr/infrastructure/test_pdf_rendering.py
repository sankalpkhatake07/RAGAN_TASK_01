"""Unit tests for PDF page rendering — real `pypdfium2`, no external
service (CODING_STANDARDS.md §8)."""

import io

import pypdfium2 as pdfium

from app.modules.ocr.infrastructure.pdf_rendering import render_pdf_pages


def _make_pdf(page_count: int) -> bytes:
    pdf = pdfium.PdfDocument.new()
    for _ in range(page_count):
        pdf.new_page(200, 200)
    buffer = io.BytesIO()
    pdf.save(buffer)
    pdf.close()
    return buffer.getvalue()


def test_render_pdf_pages_returns_one_image_per_page() -> None:
    pages = render_pdf_pages(_make_pdf(3))
    assert len(pages) == 3
    for page_bytes in pages:
        assert page_bytes.startswith(b"\x89PNG\r\n\x1a\n")


def test_render_pdf_pages_handles_single_page_document() -> None:
    pages = render_pdf_pages(_make_pdf(1))
    assert len(pages) == 1
