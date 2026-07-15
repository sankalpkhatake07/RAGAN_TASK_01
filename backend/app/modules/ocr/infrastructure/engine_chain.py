"""Builds the ordered engine fallback chain (`OCR_DESIGN.md` §9): primary
→ secondary → always-available floor. `PaddleOCRAdapter`/`EasyOCRAdapter`
are always constructed (cheap — the heavy model itself loads lazily on
first real use, see each adapter's `_get_model`/`_get_reader`) but only
ever invoked if their respective `Settings.ocr_*_enabled` flag is set;
`TesseractAdapter` has no such flag — it's always in the chain.
"""

from app.core.config import Settings
from app.modules.ocr.domain.ports.engine import OCREngineAdapterPort
from app.modules.ocr.infrastructure.engines.easyocr_adapter import EasyOCRAdapter
from app.modules.ocr.infrastructure.engines.paddleocr_adapter import PaddleOCRAdapter
from app.modules.ocr.infrastructure.engines.tesseract_adapter import TesseractAdapter


def build_engine_chain(settings: Settings) -> list[OCREngineAdapterPort]:
    return [
        PaddleOCRAdapter(enabled=settings.ocr_paddleocr_enabled),
        EasyOCRAdapter(enabled=settings.ocr_easyocr_enabled),
        TesseractAdapter(),
    ]
