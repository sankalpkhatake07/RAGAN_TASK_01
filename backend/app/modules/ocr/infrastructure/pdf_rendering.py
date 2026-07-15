"""Render each page of a PDF to a PNG image for OCR.

Uses `pypdfium2` (pure-Python-installable, no system `poppler` binary
required, unlike `pdf2image`) — more portable across deployment targets.
"""

import io

import pypdfium2 as pdfium


def render_pdf_pages(pdf_bytes: bytes, *, scale: float = 2.0) -> list[bytes]:
    """Return one PNG-encoded image per page, in page order."""

    pages: list[bytes] = []
    pdf = pdfium.PdfDocument(pdf_bytes)
    try:
        for page in pdf:
            bitmap = page.render(scale=scale)
            pil_image = bitmap.to_pil()
            buffer = io.BytesIO()
            pil_image.save(buffer, format="PNG")
            pages.append(buffer.getvalue())
            page.close()
    finally:
        pdf.close()
    return pages
