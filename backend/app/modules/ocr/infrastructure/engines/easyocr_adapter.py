"""EasyOCR engine adapter — secondary/fallback engine (`OCR_DESIGN.md`
§12/§13).

Same optional-heavy-dependency pattern as `PaddleOCRAdapter`: lazy import,
gated by `Settings.ocr_easyocr_enabled` (default `False`).
"""

import asyncio
from decimal import Decimal
from typing import Any

from app.modules.ocr.domain.enums import OCREngine
from app.modules.ocr.domain.ports.engine import (
    DetectedTextBlock,
    EngineRecognitionResult,
    OCREngineAdapterPort,
    OCREngineUnavailableError,
)


class EasyOCRAdapter(OCREngineAdapterPort):
    def __init__(self, *, enabled: bool) -> None:
        self._enabled = enabled
        self._reader: Any = None

    @property
    def engine(self) -> OCREngine:
        return OCREngine.EASYOCR

    def _get_reader(self) -> Any:
        if self._reader is not None:
            return self._reader
        try:
            import easyocr
        except ImportError as exc:
            raise OCREngineUnavailableError(
                "easyocr is not installed (poetry install --with ocr-engines)"
            ) from exc
        self._reader = easyocr.Reader(["en"], gpu=False)
        return self._reader

    async def recognize(self, image_bytes: bytes) -> EngineRecognitionResult:
        if not self._enabled:
            raise OCREngineUnavailableError("EasyOCR is disabled (OCR_EASYOCR_ENABLED=false)")
        return await asyncio.to_thread(self._recognize_sync, image_bytes)

    def _recognize_sync(self, image_bytes: bytes) -> EngineRecognitionResult:
        import io

        import numpy as np
        from PIL import Image

        reader = self._get_reader()
        with Image.open(io.BytesIO(image_bytes)) as pil_image:
            width, height = pil_image.size
            array = np.array(pil_image.convert("RGB"))

        raw_result = reader.readtext(array)
        blocks: list[DetectedTextBlock] = []
        for polygon, text, confidence in raw_result:
            xs = [point[0] for point in polygon]
            ys = [point[1] for point in polygon]
            blocks.append(
                DetectedTextBlock(
                    text=text,
                    confidence=Decimal(str(round(float(confidence), 4))),
                    bounding_box=(
                        min(xs) / width,
                        min(ys) / height,
                        max(xs) / width,
                        max(ys) / height,
                    ),
                )
            )
        return EngineRecognitionResult(engine=self.engine, blocks=blocks, language_detected=None)
