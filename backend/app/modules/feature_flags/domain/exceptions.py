"""Feature Flags domain exceptions."""

from app.domain.exceptions import ConflictError, NotFoundError


class FeatureFlagNotFoundError(NotFoundError):
    code = "FEATURE_FLAG_NOT_FOUND"


class DuplicateFeatureFlagError(ConflictError):
    """A flag with the same `key` is already registered."""

    code = "FEATURE_FLAG_ALREADY_REGISTERED"
