"""OCR engine adapter port (`ARCHITECTURE.md` §5, `OCR_DESIGN.md` §14).

Every engine (PaddleOCR, EasyOCR, Tesseract) implements this one
interface, so engine routing/fallback logic never touches a concrete
SDK — adding, replacing, or A/B testing an engine is a new adapter, not
an orchestration change.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal

from app.modules.ocr.domain.enums import OCREngine


@dataclass(frozen=True, slots=True)
class DetectedTextBlock:
    """One text line/block as natively detected by an OCR engine —
    engines return these directly; `app.modules.ocr` maps them onto
    `OCRRegion` rows (CODING_STANDARDS.md §16, distinct representations
    at each boundary)."""

    text: str
    confidence: Decimal
    bounding_box: tuple[float, float, float, float]
    """Normalized `[x0, y0, x1, y1]`, matching `OCR_DESIGN.md` §5."""


@dataclass(frozen=True, slots=True)
class EngineRecognitionResult:
    engine: OCREngine
    blocks: list[DetectedTextBlock]
    language_detected: str | None


class OCREngineUnavailableError(Exception):
    """Raised when an engine adapter's underlying dependency isn't
    installed/reachable (e.g. `OCR_PADDLEOCR_ENABLED=false`, or the
    optional `ocr-engines` dependency group isn't installed) — a plain
    `Exception`, not a `DomainError`: this is the fallback-routing
    signal the orchestrating use case catches to move to the next
    engine, never surfaced directly to a client."""


class OCREngineAdapterPort(ABC):
    @property
    @abstractmethod
    def engine(self) -> OCREngine: ...

    @abstractmethod
    async def recognize(self, image_bytes: bytes) -> EngineRecognitionResult:
        """Run OCR on a single preprocessed page image.

        Raises `OCREngineUnavailableError` if this engine cannot run at
        all (missing dependency/disabled) — the caller falls back to the
        next engine in the chain (`OCR_DESIGN.md` §9), not a hard failure.
        """
