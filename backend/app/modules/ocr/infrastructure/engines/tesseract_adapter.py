"""Tesseract engine adapter — the always-available floor tier
(`OCR_DESIGN.md` §13): lightweight, fully offline, zero GPU/model-weight
dependency. Requires the system `tesseract-ocr` binary (installed in the
production image, see `Dockerfile`) — `pytesseract` is a thin wrapper
that shells out to it, not a bundled engine.
"""

import asyncio
import io
from decimal import Decimal
from typing import Any

import pytesseract
from PIL import Image
from pytesseract import Output

from app.modules.ocr.domain.enums import OCREngine
from app.modules.ocr.domain.ports.engine import (
    DetectedTextBlock,
    EngineRecognitionResult,
    OCREngineAdapterPort,
    OCREngineUnavailableError,
)


class TesseractAdapter(OCREngineAdapterPort):
    @property
    def engine(self) -> OCREngine:
        return OCREngine.TESSERACT

    async def recognize(self, image_bytes: bytes) -> EngineRecognitionResult:
        try:
            return await asyncio.to_thread(self._recognize_sync, image_bytes)
        except pytesseract.TesseractNotFoundError as exc:
            raise OCREngineUnavailableError("tesseract binary is not installed") from exc

    def _recognize_sync(self, image_bytes: bytes) -> EngineRecognitionResult:
        with Image.open(io.BytesIO(image_bytes)) as image:
            width, height = image.size
            data = pytesseract.image_to_data(image, output_type=Output.DICT)

        blocks = self._group_into_lines(data, width=width, height=height)

        try:
            language_detected = pytesseract.image_to_osd(
                Image.open(io.BytesIO(image_bytes)), output_type=Output.DICT
            ).get("script")
        except Exception:  # noqa: BLE001
            # OSD (orientation/script detection) frequently fails on
            # sparse/low-text images — not fatal, just means "unknown."
            language_detected = None

        return EngineRecognitionResult(
            engine=self.engine, blocks=blocks, language_detected=language_detected
        )

    @staticmethod
    def _group_into_lines(data: Any, *, width: int, height: int) -> list[DetectedTextBlock]:
        # `pytesseract.image_to_data`'s `Output.DICT` shape is untyped at
        # its source (no stubs, see pyproject.toml's mypy override) —
        # `data` is genuinely `Any` here; every value is cast explicitly
        # below rather than fought with mismatched `type: ignore` codes.
        lines: dict[tuple[int, int, int], list[int]] = {}
        text_list: list[str] = data["text"]
        for index in range(len(text_list)):
            text = str(text_list[index]).strip()
            if not text:
                continue
            key = (
                int(data["block_num"][index]),
                int(data["par_num"][index]),
                int(data["line_num"][index]),
            )
            lines.setdefault(key, []).append(index)

        blocks: list[DetectedTextBlock] = []
        for word_indexes in lines.values():
            words = [str(text_list[i]).strip() for i in word_indexes]
            confidences = [
                float(data["conf"][i]) for i in word_indexes if float(data["conf"][i]) >= 0
            ]
            if not confidences:
                continue

            lefts = [int(data["left"][i]) for i in word_indexes]
            tops = [int(data["top"][i]) for i in word_indexes]
            rights = [int(data["left"][i]) + int(data["width"][i]) for i in word_indexes]
            bottoms = [int(data["top"][i]) + int(data["height"][i]) for i in word_indexes]

            blocks.append(
                DetectedTextBlock(
                    text=" ".join(words),
                    confidence=Decimal(str(round(sum(confidences) / len(confidences) / 100, 4))),
                    bounding_box=(
                        min(lefts) / width,
                        min(tops) / height,
                        max(rights) / width,
                        max(bottoms) / height,
                    ),
                )
            )
        return blocks
