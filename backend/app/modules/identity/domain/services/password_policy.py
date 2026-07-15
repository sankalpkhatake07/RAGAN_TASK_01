"""Password policy domain service (OWASP ASVS v4 §2.1.1).

Length is enforced by `PlaintextPassword.__post_init__` itself (an
invariant of the value object); this service adds the one check that
needs *two* value objects at once (password vs. email), which doesn't fit
naturally as a method on either alone.
"""

from app.modules.identity.domain.entities import User
from app.modules.identity.domain.exceptions import PasswordPolicyViolationError
from app.modules.identity.domain.value_objects import EmailAddress, PlaintextPassword


class PasswordPolicy:
    """Validates a candidate password beyond the value object's own length check."""

    def validate_for_registration(self, password: PlaintextPassword, email: EmailAddress) -> None:
        if password.correlates_with(email):
            raise PasswordPolicyViolationError(
                "Password must not contain the account email's local part"
            )

    def validate_for_reset(self, password: PlaintextPassword, user: User) -> None:
        if password.correlates_with(EmailAddress(user.email)):
            raise PasswordPolicyViolationError(
                "Password must not contain the account email's local part"
            )
