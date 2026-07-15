"""PaddleOCR engine adapter — the primary engine for printed text and
handwriting (`OCR_DESIGN.md` §12/§13).

`paddleocr` (and its `paddlepaddle` dependency) is an optional, heavy
dependency (`pyproject.toml`'s `ocr-engines` group, multi-GB, GPU-oriented)
— imported lazily inside `__init__`, never at module load time, so the
rest of the application runs correctly without it installed. Gated by
`Settings.ocr_paddleocr_enabled` (default `False`) for the same reason.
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


class PaddleOCRAdapter(OCREngineAdapterPort):
    def __init__(self, *, enabled: bool) -> None:
        self._enabled = enabled
        self._model: Any = None

    @property
    def engine(self) -> OCREngine:
        return OCREngine.PADDLEOCR

    def _get_model(self) -> Any:
        if self._model is not None:
            return self._model
        try:
            from paddleocr import PaddleOCR
        except ImportError as exc:
            raise OCREngineUnavailableError(
                "paddleocr is not installed (poetry install --with ocr-engines)"
            ) from exc
        self._model = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
        return self._model

    async def recognize(self, image_bytes: bytes) -> EngineRecognitionResult:
        if not self._enabled:
            raise OCREngineUnavailableError("PaddleOCR is disabled (OCR_PADDLEOCR_ENABLED=false)")
        return await asyncio.to_thread(self._recognize_sync, image_bytes)

    def _recognize_sync(self, image_bytes: bytes) -> EngineRecognitionResult:
        import io

        import numpy as np
        from PIL import Image

        model = self._get_model()
        with Image.open(io.BytesIO(image_bytes)) as pil_image:
            width, height = pil_image.size
            array = np.array(pil_image.convert("RGB"))

        raw_result = model.ocr(array, cls=True)
        blocks: list[DetectedTextBlock] = []
        for page in raw_result or []:
            for detection in page or []:
                polygon, (text, confidence) = detection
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
