from enum import Enum


class QuestionSource(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    PDF = "pdf"


class QuestionStatus(str, Enum):
    """`PENDING` (text question not yet answered — normally transient,
    generation runs inline) / `PROCESSING_OCR` (an image/PDF upload
    whose OCR job hasn't completed yet) / `ANSWERED` / `FAILED`."""

    PENDING = "pending"
    PROCESSING_OCR = "processing_ocr"
    ANSWERED = "answered"
    FAILED = "failed"


class FeedbackSentiment(str, Enum):
    UP = "up"
    DOWN = "down"
    NEUTRAL = "neutral"
