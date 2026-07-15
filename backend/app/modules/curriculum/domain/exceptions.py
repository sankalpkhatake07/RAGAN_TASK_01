from app.domain.exceptions import ConflictError, NotFoundError, ValidationError


class CurriculumNodeNotFoundError(NotFoundError):
    pass


class InvalidParentNodeTypeError(ValidationError):
    """Raised when a node's declared `parent_id` doesn't point at the
    correct next-higher tier (a Chapter's parent must be a Subject; a
    Topic's parent must be a Chapter; a Subject must have no parent)."""


class CurriculumNodeInUseError(ConflictError):
    """Raised when deleting a node that still has child nodes."""
