"""Pydantic request/response DTOs for the Identity API (API_SPEC.md §2).

Mapping to/from the application-layer dataclasses in
`app.modules.identity.application.dtos` happens in `router.py` — schemas
here never leak into the application layer (CODING_STANDARDS.md §16).
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    display_name: str = Field(min_length=1, max_length=200)


class RegisterResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    status: str


class LoginRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    device_label: str | None = Field(default=None, max_length=200)


class TokenPairResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int


class RefreshRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str


class LogoutRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str


class SessionSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    device_label: str | None
    ip_address: str | None
    created_at: datetime
    last_seen_at: datetime
    is_current: bool


class CurrentUserSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    email: str
    display_name: str
    status: str
    tenant_id: UUID | None
    roles: list[str]
    permissions: list[str]
    preferences: dict[str, object]


class UpdateProfileRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=1, max_length=200)


class SettingsSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferences: dict[str, object]


class UpdateSettingsRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferences: dict[str, object]


class RequestEmailVerificationResendSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class VerifyEmailRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str


class PasswordResetRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr


class PasswordResetCompleteSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str
    new_password: str = Field(min_length=1, max_length=256)


class AssignRoleRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role_name: str = Field(min_length=1, max_length=100)


class UserSummarySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    email: str
    display_name: str
    status: str
    roles: list[str]


class RoleSummarySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    name: str
    permissions: list[str]


class GenericAcceptedSchema(BaseModel):
    """Uniform response for endpoints that must not disclose whether the
    target existed (e.g. password-reset request) — always the same body."""

    model_config = ConfigDict(extra="forbid")

    message: str = "If the request is valid, it has been processed."
