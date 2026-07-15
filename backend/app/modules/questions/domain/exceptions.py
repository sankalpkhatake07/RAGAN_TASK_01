"""Domain exceptions for Question Orchestration."""

from app.domain.exceptions import ConflictError, NotFoundError, ValidationError


class QuestionNotFoundError(NotFoundError):
    pass


class IllegalQuestionStateError(ConflictError):
    pass


class EmptyQuestionTextError(ValidationError):
    pass
