from app.domain.exceptions import ConflictError, NotFoundError


class DeadLetterEntryNotFoundError(NotFoundError):
    code = "DEAD_LETTER_ENTRY_NOT_FOUND"


class DeadLetterEntryAlreadyReplayedError(ConflictError):
    code = "DEAD_LETTER_ENTRY_ALREADY_REPLAYED"
