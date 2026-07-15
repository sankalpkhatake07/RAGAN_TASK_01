"""Identity-module enums."""

from enum import StrEnum


class UserStatus(StrEnum):
    """Lifecycle state of a user account."""

    PENDING_VERIFICATION = "pending_verification"
    ACTIVE = "active"
    LOCKED = "locked"
    DISABLED = "disabled"


class AuditAction(StrEnum):
    """Every auditable authentication/authorization event (SECURITY.md §7).

    Values are the `audit_logs.action` strings — stable, append-only; a
    value is never renamed or removed once shipped, only added to.
    """

    USER_REGISTERED = "user.registered"
    LOGIN_SUCCESS = "auth.login_success"
    LOGIN_FAILURE = "auth.login_failure"
    LOGOUT = "auth.logout"
    TOKEN_REFRESHED = "auth.token_refreshed"
    TOKEN_REUSE_DETECTED = "auth.token_reuse_detected"
    ACCOUNT_LOCKED = "auth.account_locked"
    ACCOUNT_UNLOCKED = "auth.account_unlocked"
    SESSION_REVOKED = "auth.session_revoked"
    EMAIL_VERIFICATION_REQUESTED = "auth.email_verification_requested"
    EMAIL_VERIFIED = "auth.email_verified"
    PASSWORD_RESET_REQUESTED = "auth.password_reset_requested"
    PASSWORD_RESET_COMPLETED = "auth.password_reset_completed"
    ROLE_ASSIGNED = "auth.role_assigned"
    ROLE_REVOKED = "auth.role_revoked"
    BOOTSTRAP_ADMIN_CREATED = "auth.bootstrap_admin_created"


class RoleName(StrEnum):
    """The fixed set of roles seeded by the Milestone 2 migration (SECURITY.md §2)."""

    STUDENT = "student"
    GUEST = "guest"
    CONTENT_ADMIN = "content_admin"
    PLATFORM_ADMIN = "platform_admin"
    SUPPORT_AGENT = "support_agent"
    SYSTEM_WORKER = "system_worker"
