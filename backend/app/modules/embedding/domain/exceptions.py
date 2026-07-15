"""Embedding domain exceptions."""

from app.domain.exceptions import (
    ConflictError,
    NotFoundError,
    UpstreamUnavailableError,
    ValidationError,
)


class EmbeddingJobNotFoundError(NotFoundError):
    code = "EMBEDDING_JOB_NOT_FOUND"


class EmbeddingVersionNotFoundError(NotFoundError):
    code = "EMBEDDING_VERSION_NOT_FOUND"


class NoActiveEmbeddingVersionError(ValidationError):
    """Raised when an embedding job is submitted with no explicit
    `embedding_version_id` and no `EmbeddingVersion` is currently
    active."""

    code = "NO_ACTIVE_EMBEDDING_VERSION"


class SourceNotReadyError(ValidationError):
    """Raised when the source chunking `ProcessingJob` isn't in an
    embeddable terminal state (`completed`/`degraded`) yet."""

    code = "SOURCE_NOT_READY"


class EmbeddingJobNotRetryableError(ConflictError):
    code = "EMBEDDING_JOB_NOT_RETRYABLE"


class EmbeddingJobNotCancellableError(ConflictError):
    code = "EMBEDDING_JOB_NOT_CANCELLABLE"


class EmbeddingVersionAlreadyActiveError(ConflictError):
    code = "EMBEDDING_VERSION_ALREADY_ACTIVE"


class EmbeddingProviderUnavailableError(UpstreamUnavailableError):
    """Raised by an `EmbeddingProviderPort` adapter when its backing
    provider (API, local model, server) cannot be reached or isn't
    configured — mirrors `app.modules.ocr.domain.ports.engine.
    OCREngineUnavailableError`."""

    code = "EMBEDDING_PROVIDER_UNAVAILABLE"


class DegenerateEmbeddingError(ValidationError):
    """Raised when a provider returns a vector that fails the basic
    quality gate (wrong dimension, NaN/Inf components, or an
    effectively-zero norm) — design explanation §4's checksum/quality
    validation."""

    code = "DEGENERATE_EMBEDDING"


class InvalidEmbeddingPayloadError(ValidationError):
    """Raised when a Qdrant payload fails validation before upsert
    (design explanation §5's "Payload Validation")."""

    code = "INVALID_EMBEDDING_PAYLOAD"
