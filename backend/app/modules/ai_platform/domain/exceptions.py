"""AI Platform domain exceptions.

Subclass the shared `app.domain.exceptions` hierarchy (CODING_STANDARDS.md
§5) so the existing exception handler maps every one of these to the
correct HTTP status without a module-specific handler.
"""

from app.domain.exceptions import ConflictError, NotFoundError, ValidationError


class ModelNotFoundError(NotFoundError):
    code = "MODEL_NOT_FOUND"


class NoActiveModelForCapabilityError(NotFoundError):
    """Raised when no `active` model version carries the requested
    capability tag (Milestone 8's `llm_router` node)."""

    code = "NO_ACTIVE_MODEL_FOR_CAPABILITY"


class ModelVersionNotFoundError(NotFoundError):
    code = "MODEL_VERSION_NOT_FOUND"


class PromptTemplateNotFoundError(NotFoundError):
    code = "PROMPT_TEMPLATE_NOT_FOUND"


class PromptVersionNotFoundError(NotFoundError):
    code = "PROMPT_VERSION_NOT_FOUND"


class DuplicateModelError(ConflictError):
    """A model with the same `(name, provider)` is already registered."""

    code = "MODEL_ALREADY_REGISTERED"


class DuplicateModelVersionError(ConflictError):
    """A version with the same `(model_id, version_label)` already exists."""

    code = "MODEL_VERSION_ALREADY_REGISTERED"


class DuplicatePromptTemplateError(ConflictError):
    """A prompt template with the same `key` is already registered."""

    code = "PROMPT_TEMPLATE_ALREADY_REGISTERED"


class DuplicatePromptVersionError(ConflictError):
    """A version with the same `(template_id, version_label)` already exists."""

    code = "PROMPT_VERSION_ALREADY_REGISTERED"


class IllegalRolloutTransitionError(ConflictError):
    """Raised when a promotion does not follow the legal `shadow -> canary
    -> active -> deprecated` lifecycle (`AI_PLATFORM.md` §1/§2)."""

    code = "ILLEGAL_ROLLOUT_TRANSITION"


class PromptVersionAlreadyActiveError(ConflictError):
    """Raised when promoting a prompt version to `active` while another
    version of the same template is already `active` — prompt resolution
    must be deterministic (exactly one active version per template),
    unlike model versions where multiple active entries are expected for
    routing/failover across providers."""

    code = "PROMPT_VERSION_ALREADY_ACTIVE"


class InvalidPromptTemplateSyntaxError(ValidationError):
    """Raised when a `PromptVersion.body` fails to parse as Jinja2 —
    caught at registration time, never persisted malformed."""

    code = "INVALID_PROMPT_TEMPLATE_SYNTAX"


class UndeclaredTemplateVariableError(ValidationError):
    """Raised when the template body references a variable (`{{ x }}`)
    that isn't declared in the version's `prompt_variables` rows —
    catches a typo before it ships, not at render time."""

    code = "UNDECLARED_TEMPLATE_VARIABLE"


class MissingRequiredVariableError(ValidationError):
    """Raised at render/preview time when a required variable has
    neither a caller-supplied value nor a declared default."""

    code = "MISSING_REQUIRED_VARIABLE"


class PromptVersionNotApprovedError(ConflictError):
    """Raised when promoting a version to `active` before it has been
    `APPROVED` (design explanation's Approval Workflow gate)."""

    code = "PROMPT_VERSION_NOT_APPROVED"


class PromptVersionAlreadyDecidedError(ConflictError):
    """Raised when approving/rejecting a version not currently `PENDING`."""

    code = "PROMPT_VERSION_ALREADY_DECIDED"


class PromptVersionNotRollbackableError(ConflictError):
    """Raised when attempting to roll back to a version not currently
    `DEPRECATED` — rollback is only a meaningful operation against a
    version that was once live and later superseded."""

    code = "PROMPT_VERSION_NOT_ROLLBACKABLE"


class PromptTemplateInUseError(ConflictError):
    """Raised when deleting a template that still has an `active`
    version — a template in production use can't be deleted out from
    under its consumers."""

    code = "PROMPT_TEMPLATE_IN_USE"
