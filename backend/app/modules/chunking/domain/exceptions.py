"""Chunking domain exceptions."""

from app.domain.exceptions import ConflictError, NotFoundError, ValidationError


class ProcessingJobNotFoundError(NotFoundError):
    code = "PROCESSING_JOB_NOT_FOUND"


class ChunkNotFoundError(NotFoundError):
    code = "CHUNK_NOT_FOUND"


class SourceNotReadyError(ValidationError):
    """Raised when the source `OCRJob` isn't in a chunkable terminal state
    (`completed`/`degraded`) yet."""

    code = "SOURCE_NOT_READY"


class ProcessingJobNotRetryableError(ConflictError):
    code = "PROCESSING_JOB_NOT_RETRYABLE"


class ProcessingJobNotCancellableError(ConflictError):
    code = "PROCESSING_JOB_NOT_CANCELLABLE"
