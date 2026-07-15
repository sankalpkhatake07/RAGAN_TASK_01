"""Application-layer request/response DTOs.

Plain dataclasses (CODING_STANDARDS.md §11) — Pydantic API schemas map to
and from these at the API boundary, never the other way around.
"""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class RegisterUserRequest:
    email: str
    password: str
    display_name: str
    tenant_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class RegisterUserResponse:
    user_id: UUID
    status: str


@dataclass(frozen=True, slots=True)
class LoginRequest:
    email: str
    password: str
    tenant_id: UUID | None
    ip_address: str | None
    user_agent: str | None
    device_label: str | None


@dataclass(frozen=True, slots=True)
class TokenPairResponse:
    access_token: str
    refresh_token: str
    expires_in_seconds: int
    session_id: UUID


@dataclass(frozen=True, slots=True)
class RefreshTokenRequest:
    refresh_token: str
    ip_address: str | None
    user_agent: str | None


@dataclass(frozen=True, slots=True)
class LogoutRequest:
    refresh_token: str


@dataclass(frozen=True, slots=True)
class SessionSummary:
    id: UUID
    device_label: str | None
    ip_address: str | None
    created_at: datetime
    last_seen_at: datetime
    is_current: bool


@dataclass(frozen=True, slots=True)
class ListSessionsRequest:
    user_id: UUID
    current_session_id: UUID


@dataclass(frozen=True, slots=True)
class RevokeSessionRequest:
    user_id: UUID
    session_id: UUID


@dataclass(frozen=True, slots=True)
class RequestEmailVerificationRequest:
    user_id: UUID


@dataclass(frozen=True, slots=True)
class VerifyEmailRequest:
    token: str


@dataclass(frozen=True, slots=True)
class RequestPasswordResetRequest:
    email: str
    tenant_id: UUID | None


@dataclass(frozen=True, slots=True)
class ResetPasswordRequest:
    token: str
    new_password: str


@dataclass(frozen=True, slots=True)
class AssignRoleRequest:
    actor_id: UUID
    target_user_id: UUID
    role_name: str


@dataclass(frozen=True, slots=True)
class BootstrapAdminRequest:
    """First-deployment operational bootstrap (RC-1 Phase 5) — issued only
    from the CLI (`scripts/bootstrap_admin.py`), never a REST endpoint."""

    email: str
    password: str
    display_name: str
    tenant_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class BootstrapAdminResponse:
    user_id: UUID
    user_created: bool
    role_granted: bool


@dataclass(frozen=True, slots=True)
class CurrentUserResponse:
    id: UUID
    email: str
    display_name: str
    status: str
    tenant_id: UUID | None
    roles: frozenset[str] = field(default_factory=frozenset)
    permissions: frozenset[str] = field(default_factory=frozenset)
    preferences: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class UpdateProfileRequest:
    actor_id: UUID
    display_name: str


@dataclass(frozen=True, slots=True)
class UpdateSettingsRequest:
    actor_id: UUID
    preferences: dict[str, object]


@dataclass(frozen=True, slots=True)
class SettingsResponse:
    preferences: dict[str, object]


@dataclass(frozen=True, slots=True)
class ListUsersRequest:
    tenant_id: UUID | None
    limit: int = 20
    offset: int = 0


@dataclass(frozen=True, slots=True)
class UserSummary:
    id: UUID
    email: str
    display_name: str
    status: str
    roles: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True, slots=True)
class RoleSummary:
    id: UUID
    name: str
    permissions: frozenset[str] = field(default_factory=frozenset)
