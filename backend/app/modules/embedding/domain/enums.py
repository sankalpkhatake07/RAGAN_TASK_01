"""Embedding module enums."""

from enum import StrEnum


class EmbeddingProvider(StrEnum):
    """Supported embedding providers (design explanation §2)."""

    OPENAI = "openai"
    GEMINI = "gemini"
    SENTENCE_TRANSFORMERS = "sentence_transformers"
    OLLAMA = "ollama"
    HASHING = "hashing"
    """The always-available floor provider — real feature-hashing (the
    "hashing trick"), not a stub. Plays the same role Tesseract plays for
    OCR: no API key, no network, no model download, deterministic."""


class AuditAction(StrEnum):
    """Every auditable embedding action (SECURITY.md §7), mirroring every
    other module's stable, append-only convention."""

    JOB_SUBMITTED = "embedding.job_submitted"
    JOB_CANCELLED = "embedding.job_cancelled"
    JOB_RETRIED = "embedding.job_retried"
    EMBEDDINGS_DELETED = "embedding.embeddings_deleted"
    VERSION_ACTIVATED = "embedding.version_activated"
