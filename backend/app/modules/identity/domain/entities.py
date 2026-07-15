"""Identity domain entities.

Plain dataclasses extending `app.domain.base_entity.BaseEntity`/
`AggregateRoot` (CODING_STANDARDS.md §11) — behavior that only touches a
single entity's own state lives here as a method; anything that needs a
repository or spans multiple entities belongs in an application use case.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import UUID

from app.domain.base_entity import AggregateRoot, BaseEntity
from app.modules.identity.domain.enums import UserStatus
from app.shared.utils.datetime_utils import utc_now


@dataclass(kw_only=True)
class User(AggregateRoot):
    """A registered account. `tenant_id=None` means a direct-consumer user
    (DATABASE.md §0) rather than an institutional one."""

    tenant_id: UUID | None = None
    email: str
    password_hash: str | None = None
    display_name: str
    status: UserStatus = UserStatus.PENDING_VERIFICATION
    email_verified_at: datetime | None = None
    failed_login_attempts: int = 0
    locked_until: datetime | None = None
    role_names: frozenset[str] = field(default_factory=frozenset)
    preferences: dict[str, object] = field(default_factory=dict)
    """Student Settings (Milestone 12) — free-form, student-owned
    preferences (grade level, subject focus, notification opt-in,
    preferred response format). Deliberately a JSON bag rather than
    named columns: these are UI-facing preferences with no invariant
    this module's domain logic needs to enforce, unlike `status`/
    `locked_until` (real state-machine fields)."""

    def update_profile(self, *, display_name: str) -> None:
        self.display_name = display_name
        self.touch()

    def update_preferences(self, preferences: dict[str, object]) -> None:
        self.preferences = {**self.preferences, **preferences}
        self.touch()

    def is_locked(self, *, now: datetime | None = None) -> bool:
        current_time = now or utc_now()
        return self.locked_until is not None and self.locked_until > current_time

    def register_failed_login(self, *, max_attempts: int, lockout_duration: timedelta) -> bool:
        """Record a failed login attempt; returns True if this attempt locked the account."""

        self.failed_login_attempts += 1
        self.touch()
        if self.failed_login_attempts >= max_attempts:
            self.locked_until = utc_now() + lockout_duration
            self.status = UserStatus.LOCKED
            return True
        return False

    def register_successful_login(self) -> None:
        self.failed_login_attempts = 0
        self.locked_until = None
        if self.status == UserStatus.LOCKED:
            self.status = UserStatus.ACTIVE
        self.touch()

    def mark_email_verified(self) -> None:
        self.email_verified_at = utc_now()
        if self.status == UserStatus.PENDING_VERIFICATION:
            self.status = UserStatus.ACTIVE
        self.touch()

    def set_password_hash(self, password_hash: str) -> None:
        self.password_hash = password_hash
        self.touch()

    @property
    def is_email_verified(self) -> bool:
        return self.email_verified_at is not None


@dataclass(kw_only=True)
class Role(AggregateRoot):
    """A named, permission-bearing role (SECURITY.md §2)."""

    name: str
    permissions: frozenset[str] = field(default_factory=frozenset)


@dataclass(kw_only=True)
class Session(AggregateRoot):
    """A single device/browser login session (DATABASE.md §2)."""

    user_id: UUID
    device_label: str | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    last_seen_at: datetime = field(default_factory=utc_now)
    revoked_at: datetime | None = None

    @property
    def is_revoked(self) -> bool:
        return self.revoked_at is not None

    def revoke(self) -> None:
        if not self.is_revoked:
            self.revoked_at = utc_now()
        self.touch()

    def touch_activity(self) -> None:
        self.last_seen_at = utc_now()
        self.touch()

    def has_exceeded_absolute_lifetime(self, *, max_lifetime: timedelta) -> bool:
        return utc_now() > self.created_at + max_lifetime


@dataclass(kw_only=True)
class RefreshToken(BaseEntity):
    """One rotation-chain link of an opaque refresh token (SECURITY.md §1).

    `token_hash` is a SHA-256 hex digest of the raw token — the raw value
    is never persisted or logged (see `app.modules.identity.infrastructure.
    token_signer` for where the raw value briefly exists, only in memory).
    """

    user_id: UUID
    session_id: UUID
    token_hash: str
    expires_at: datetime
    revoked: bool = False

    @property
    def is_expired(self) -> bool:
        return utc_now() > self.expires_at

    def revoke(self) -> None:
        self.revoked = True


@dataclass(kw_only=True)
class VerificationToken(BaseEntity):
    """Shared shape for email-verification and password-reset tokens
    (both are opaque, hashed, single-use, short-lived)."""

    user_id: UUID
    token_hash: str
    expires_at: datetime
    used_at: datetime | None = None

    @property
    def is_expired(self) -> bool:
        return utc_now() > self.expires_at

    @property
    def is_used(self) -> bool:
        return self.used_at is not None

    @property
    def is_valid(self) -> bool:
        return not self.is_expired and not self.is_used

    def mark_used(self) -> None:
        self.used_at = utc_now()


@dataclass(kw_only=True)
class EmailVerificationToken(VerificationToken):
    """Proves control of the email address at registration time."""


@dataclass(kw_only=True)
class PasswordResetToken(VerificationToken):
    """Authorizes a single password reset."""
