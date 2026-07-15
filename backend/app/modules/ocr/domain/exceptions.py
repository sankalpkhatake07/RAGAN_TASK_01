"""OCR domain exceptions."""

from app.domain.exceptions import ConflictError, NotFoundError, ValidationError


class OCRJobNotFoundError(NotFoundError):
    code = "OCR_JOB_NOT_FOUND"


class OCRResultNotFoundError(NotFoundError):
    code = "OCR_RESULT_NOT_FOUND"


class UnsupportedFileTypeError(ValidationError):
    code = "UNSUPPORTED_FILE_TYPE"


class FileTooLargeError(ValidationError):
    code = "FILE_TOO_LARGE"


class ImageUnreadableError(ValidationError):
    code = "IMAGE_UNREADABLE"


class MalwareDetectedError(ValidationError):
    code = "MALWARE_DETECTED"


class OCRJobNotCancellableError(ConflictError):
    """Raised when cancelling a job that has already left the `QUEUED` state."""

    code = "OCR_JOB_NOT_CANCELLABLE"


class OCRJobNotRetryableError(ConflictError):
    """Raised when retrying a job that isn't in a terminal failure state."""

    code = "OCR_JOB_NOT_RETRYABLE"
