"""Repository ports for every Identity aggregate.

Each extends the generic `RepositoryPort[EntityT]` from Milestone 1
(`app.domain.ports.repository`) with domain-meaningful methods
(CODING_STANDARDS.md §14) — no generic CRUD passthroughs beyond the
primitive get/add/delete the base already defines.
"""

from abc import abstractmethod
from datetime import datetime
from uuid import UUID

from app.domain.ports.repository import RepositoryPort
from app.modules.identity.domain.entities import (
    EmailVerificationToken,
    PasswordResetToken,
    RefreshToken,
    Role,
    Session,
    User,
)


class UserRepositoryPort(RepositoryPort[User]):
    @abstractmethod
    async def get_by_email(self, email: str, *, tenant_id: UUID | None) -> User | None:
        """Look up a user by normalized email within a tenant scope.

        `tenant_id` is mandatory (not optional-with-a-default) per
        CODING_STANDARDS.md §14 — a caller cannot forget to scope this
        query (SECURITY.md §2a).
        """

    @abstractmethod
    async def email_exists(self, email: str, *, tenant_id: UUID | None) -> bool:
        """Return whether an account with this email already exists in this tenant scope."""

    @abstractmethod
    async def save(self, entity: User) -> None:
        """Persist mutations to an already-tracked user (status, lockout, password, etc.)."""

    @abstractmethod
    async def assign_role(self, user_id: UUID, role_id: UUID) -> None:
        """Grant `user_id` the role identified by `role_id` (idempotent)."""

    @abstractmethod
    async def list_users(
        self, *, tenant_id: UUID | None, limit: int = 20, offset: int = 0
    ) -> list[User]:
        """User Management (Milestone 12, Admin Features) — paginated,
        tenant-scoped listing."""


class RoleRepositoryPort(RepositoryPort[Role]):
    @abstractmethod
    async def get_by_name(self, name: str) -> Role | None: ...

    @abstractmethod
    async def list_by_names(self, names: frozenset[str]) -> list[Role]: ...


class SessionRepositoryPort(RepositoryPort[Session]):
    @abstractmethod
    async def save(self, entity: Session) -> None:
        """Persist mutations to an already-tracked session (last_seen_at, revoked_at)."""

    @abstractmethod
    async def list_active_for_user(self, user_id: UUID) -> list[Session]:
        """Return every non-revoked session for a user, most-recently-active first."""

    @abstractmethod
    async def revoke_all_for_user(self, user_id: UUID) -> list[UUID]:
        """Revoke every active session for a user; returns the revoked session IDs
        (used to also push each onto the Redis denylist)."""


class RefreshTokenRepositoryPort(RepositoryPort[RefreshToken]):
    @abstractmethod
    async def get_by_token_hash(self, token_hash: str) -> RefreshToken | None: ...

    @abstractmethod
    async def revoke(self, token_id: UUID) -> None:
        """Revoke a single refresh token (the normal rotation-on-use path)."""

    @abstractmethod
    async def revoke_all_for_session(self, session_id: UUID) -> None:
        """Revoke every refresh token issued under a session (reuse-detection response)."""


class EmailVerificationTokenRepositoryPort(RepositoryPort[EmailVerificationToken]):
    @abstractmethod
    async def get_by_token_hash(self, token_hash: str) -> EmailVerificationToken | None: ...

    @abstractmethod
    async def mark_used(self, token_id: UUID, used_at: datetime) -> None: ...


class PasswordResetTokenRepositoryPort(RepositoryPort[PasswordResetToken]):
    @abstractmethod
    async def get_by_token_hash(self, token_hash: str) -> PasswordResetToken | None: ...

    @abstractmethod
    async def mark_used(self, token_id: UUID, used_at: datetime) -> None: ...
