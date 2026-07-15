from app.domain.exceptions import ConflictError, NotFoundError


class DocumentNotFoundError(NotFoundError):
    pass


class IllegalDocumentStateError(ConflictError):
    pass
