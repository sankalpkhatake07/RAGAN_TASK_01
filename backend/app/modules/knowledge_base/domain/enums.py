from enum import Enum


class DocumentStatus(str, Enum):
    """`PROCESSING` covers both the OCR and chunking legs (poll-triggered
    completion, the same pattern `questions.QuestionStatus.PROCESSING_OCR`
    established) — a document doesn't need a caller-visible distinction
    between "OCR running" and "chunking running", only "not ready yet"."""

    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"
    SUPERSEDED = "superseded"
