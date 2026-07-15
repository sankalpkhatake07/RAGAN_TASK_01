"""In-memory fakes for application-layer unit tests.

`IdentityUnitOfWork` (infrastructure) is a concrete class, not a port —
a known, documented DIP gap (see this milestone's Architecture Review) —
so these fakes duck-type its surface rather than formally implementing an
interface. Test files are excluded from `mypy --strict`
(`pyproject.toml`), so this doesn't need to nominally satisfy the type
checker; it only needs to behave identically to the real thing for every
method a use case calls.
"""

from dataclasses import dataclass, field
from datetime import datetime
from types import TracebackType
from uuid import UUID

from app.domain.audit_log_entry import AuditLogEntry
from app.domain.ports.rate_limiter_port import RateLimiterPort, RateLimitResult
from app.modules.identity.domain.entities import (
    EmailVerificationToken,
    PasswordResetToken,
    RefreshToken,
    Role,
    Session,
    User,
)
from app.modules.identity.domain.ports.notifications import EmailSenderPort
from app.modules.identity.domain.ports.security import (
    AccessTokenClaims,
    PasswordHasherPort,
    TokenSignerPort,
)
from app.modules.identity.domain.ports.session_cache import SessionRevocationCachePort


class FakeUserRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, User] = {}
        self.assigned_roles: dict[UUID, set[UUID]] = {}

    async def get_by_id(self, entity_id: UUID) -> User | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: User) -> User:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_email(self, email: str, *, tenant_id: UUID | None) -> User | None:
        return next(
            (u for u in self.by_id.values() if u.email == email and u.tenant_id == tenant_id),
            None,
        )

    async def email_exists(self, email: str, *, tenant_id: UUID | None) -> bool:
        return any(u.email == email and u.tenant_id == tenant_id for u in self.by_id.values())

    async def save(self, entity: User) -> None:
        self.by_id[entity.id] = entity

    async def assign_role(self, user_id: UUID, role_id: UUID) -> None:
        self.assigned_roles.setdefault(user_id, set()).add(role_id)

    async def list_users(
        self, *, tenant_id: UUID | None, limit: int = 20, offset: int = 0
    ) -> list[User]:
        results = [u for u in self.by_id.values() if u.tenant_id == tenant_id]
        results.sort(key=lambda u: u.created_at, reverse=True)
        return results[offset : offset + limit]


class FakeRoleRepository:
    def __init__(self, roles: list[Role] | None = None) -> None:
        self.by_id: dict[UUID, Role] = {role.id: role for role in (roles or [])}

    async def get_by_id(self, entity_id: UUID) -> Role | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: Role) -> Role:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_name(self, name: str) -> Role | None:
        return next((r for r in self.by_id.values() if r.name == name), None)

    async def list_by_names(self, names: frozenset[str]) -> list[Role]:
        return [r for r in self.by_id.values() if r.name in names]


class FakeSessionRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, Session] = {}

    async def get_by_id(self, entity_id: UUID) -> Session | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: Session) -> Session:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def save(self, entity: Session) -> None:
        self.by_id[entity.id] = entity

    async def list_active_for_user(self, user_id: UUID) -> list[Session]:
        return [s for s in self.by_id.values() if s.user_id == user_id and s.revoked_at is None]

    async def revoke_all_for_user(self, user_id: UUID) -> list[UUID]:
        ids = []
        for s in await self.list_active_for_user(user_id):
            s.revoke()
            ids.append(s.id)
        return ids


class FakeRefreshTokenRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, RefreshToken] = {}

    async def get_by_id(self, entity_id: UUID) -> RefreshToken | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: RefreshToken) -> RefreshToken:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_token_hash(self, token_hash: str) -> RefreshToken | None:
        return next((t for t in self.by_id.values() if t.token_hash == token_hash), None)

    async def revoke(self, token_id: UUID) -> None:
        if token_id in self.by_id:
            self.by_id[token_id].revoke()

    async def revoke_all_for_session(self, session_id: UUID) -> None:
        for token in self.by_id.values():
            if token.session_id == session_id:
                token.revoke()


class FakeEmailVerificationTokenRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, EmailVerificationToken] = {}

    async def get_by_id(self, entity_id: UUID) -> EmailVerificationToken | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: EmailVerificationToken) -> EmailVerificationToken:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_token_hash(self, token_hash: str) -> EmailVerificationToken | None:
        return next((t for t in self.by_id.values() if t.token_hash == token_hash), None)

    async def mark_used(self, token_id: UUID, used_at: datetime) -> None:
        if token_id in self.by_id:
            self.by_id[token_id].mark_used()


class FakePasswordResetTokenRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, PasswordResetToken] = {}

    async def get_by_id(self, entity_id: UUID) -> PasswordResetToken | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: PasswordResetToken) -> PasswordResetToken:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_token_hash(self, token_hash: str) -> PasswordResetToken | None:
        return next((t for t in self.by_id.values() if t.token_hash == token_hash), None)

    async def mark_used(self, token_id: UUID, used_at: datetime) -> None:
        if token_id in self.by_id:
            self.by_id[token_id].mark_used()


class FakeAuditLogRepository:
    def __init__(self) -> None:
        self.entries: list[AuditLogEntry] = []

    async def get_by_id(self, entity_id: UUID) -> AuditLogEntry | None:
        return next((e for e in self.entries if e.id == entity_id), None)

    async def add(self, entity: AuditLogEntry) -> AuditLogEntry:
        self.entries.append(entity)
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.entries = [e for e in self.entries if e.id != entity_id]

    async def list_for_actor(
        self, actor_id: UUID, *, since: datetime | None = None
    ) -> list[AuditLogEntry]:
        return [e for e in self.entries if e.actor_id == actor_id]


class FakeIdentityUnitOfWork:
    """Duck-types `IdentityUnitOfWork`'s surface with in-memory repositories."""

    def __init__(self) -> None:
        self.users = FakeUserRepository()
        self.roles = FakeRoleRepository()
        self.sessions = FakeSessionRepository()
        self.refresh_tokens = FakeRefreshTokenRepository()
        self.email_verification_tokens = FakeEmailVerificationTokenRepository()
        self.password_reset_tokens = FakePasswordResetTokenRepository()
        self.audit_logs = FakeAuditLogRepository()
        self.committed = False

    async def __aenter__(self) -> "FakeIdentityUnitOfWork":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    async def commit(self) -> None:
        self.committed = True

    async def rollback(self) -> None:
        pass


class FakePasswordHasher(PasswordHasherPort):
    """Deliberately not real Argon2id — fast, deterministic, for use-case
    tests that care about *control flow*, not hashing correctness (that's
    covered by `test_password_hasher.py` against the real adapter)."""

    def hash(self, plaintext: str) -> str:
        return f"hashed::{plaintext}"

    def verify(self, plaintext: str, password_hash: str) -> bool:
        return password_hash == f"hashed::{plaintext}"

    def needs_rehash(self, password_hash: str) -> bool:
        return False


@dataclass
class FakeTokenSigner(TokenSignerPort):
    issued: list[dict[str, object]] = field(default_factory=list)

    def issue_access_token(
        self,
        *,
        user_id,
        tenant_id,
        session_id,
        permissions,
        ttl,  # noqa: ANN001
    ) -> str:
        self.issued.append(
            {
                "user_id": user_id,
                "tenant_id": tenant_id,
                "session_id": session_id,
                "permissions": permissions,
            }
        )
        return f"fake-access-token-{len(self.issued)}"

    def verify_access_token(self, token: str) -> AccessTokenClaims:
        raise NotImplementedError("not exercised by these tests")

    def decode_unverified_for_logging(self, token: str) -> dict[str, object]:
        return {}


class FakeEmailSender(EmailSenderPort):
    def __init__(self) -> None:
        self.verification_emails: list[tuple[User, str]] = []
        self.reset_emails: list[tuple[User, str]] = []

    async def send_verification_email(self, user: User, raw_token: str) -> None:
        self.verification_emails.append((user, raw_token))

    async def send_password_reset_email(self, user: User, raw_token: str) -> None:
        self.reset_emails.append((user, raw_token))


class FakeSessionRevocationCache(SessionRevocationCachePort):
    def __init__(self) -> None:
        self.denied: set[UUID] = set()

    async def deny(self, session_id: UUID, *, ttl) -> None:  # noqa: ANN001
        self.denied.add(session_id)

    async def is_denied(self, session_id: UUID) -> bool:
        return session_id in self.denied


@dataclass
class FakeRateLimiter(RateLimiterPort):
    allow: bool = True

    async def check(self, key: str, *, max_requests: int, window_seconds: int) -> RateLimitResult:
        return RateLimitResult(
            allowed=self.allow,
            limit=max_requests,
            remaining=max_requests if self.allow else 0,
            reset_after_seconds=0,
        )
