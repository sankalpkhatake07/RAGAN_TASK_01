"""Identity value objects.

Plain dataclasses, not Pydantic models — Pydantic stays at the API
boundary (CODING_STANDARDS.md §11). Validation here is the domain's own
invariant, independent of whatever the API layer additionally checks.
"""

from dataclasses import dataclass

from email_validator import EmailNotValidError, validate_email

from app.modules.identity.domain.exceptions import PasswordPolicyViolationError, WeakEmailError


@dataclass(frozen=True, slots=True)
class EmailAddress:
    """A validated, normalized email address."""

    value: str

    def __post_init__(self) -> None:
        try:
            result = validate_email(self.value, check_deliverability=False)
        except EmailNotValidError as exc:
            raise WeakEmailError(f"'{self.value}' is not a valid email address") from exc
        object.__setattr__(self, "value", result.normalized)

    def __str__(self) -> str:
        return self.value

    @property
    def local_part(self) -> str:
        return self.value.split("@", 1)[0]

    @property
    def masked(self) -> str:
        """A human-readable, non-sensitive form safe to put in a log line.

        `j***@example.com` rather than the full address — logs should
        never carry a fully reversible identifier for a security-sensitive
        event (SECURITY.md: "no sensitive data in logs").
        """

        local, _, domain = self.value.partition("@")
        visible = local[:1] or "*"
        return f"{visible}***@{domain}"


@dataclass(frozen=True, slots=True)
class PlaintextPassword:
    """A candidate password, validated against the policy before it is ever hashed.

    Deliberately never logged, never `repr()`-friendly beyond the default
    dataclass repr being suppressed — see `__repr__` override.
    """

    value: str
    min_length: int

    def __post_init__(self) -> None:
        if len(self.value) < self.min_length:
            raise PasswordPolicyViolationError(
                f"Password must be at least {self.min_length} characters"
            )

    def correlates_with(self, email: EmailAddress) -> bool:
        """Return True if the password trivially contains the email's local part."""

        return email.local_part.lower() in self.value.lower()

    def __repr__(self) -> str:
        return "PlaintextPassword(***)"
