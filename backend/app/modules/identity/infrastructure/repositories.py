"""SQLAlchemy repository adapters implementing every Identity repository port.

Each extends Milestone 1's `BaseSQLAlchemyRepository` for the primitive
get/add/delete mechanics and adds the domain-meaningful queries its port
declares (CODING_STANDARDS.md §14).
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.infrastructure.db.repository import BaseSQLAlchemyRepository
from app.modules.identity.domain.entities import (
    EmailVerificationToken,
    PasswordResetToken,
    RefreshToken,
    Role,
    Session,
    User,
)
from app.modules.identity.domain.enums import UserStatus
from app.modules.identity.domain.ports.repositories import (
    EmailVerificationTokenRepositoryPort,
    PasswordResetTokenRepositoryPort,
    RefreshTokenRepositoryPort,
    RoleRepositoryPort,
    SessionRepositoryPort,
    UserRepositoryPort,
)
from app.modules.identity.infrastructure.models import (
    EmailVerificationTokenModel,
    PasswordResetTokenModel,
    RefreshTokenModel,
    RoleModel,
    SessionModel,
    UserModel,
)
from app.shared.utils.datetime_utils import utc_now


class UserRepository(BaseSQLAlchemyRepository[User, UserModel], UserRepositoryPort):
    model_type = UserModel

    def _to_entity(self, model: UserModel) -> User:
        return User(
            id=model.id,
            tenant_id=model.tenant_id,
            email=model.email,
            password_hash=model.password_hash,
            display_name=model.display_name,
            status=UserStatus(model.status),
            email_verified_at=model.email_verified_at,
            failed_login_attempts=model.failed_login_attempts,
            locked_until=model.locked_until,
            role_names=frozenset(role.name for role in model.roles),
            preferences=dict(model.preferences),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: User) -> UserModel:
        return UserModel(
            id=entity.id,
            tenant_id=entity.tenant_id,
            email=entity.email,
            password_hash=entity.password_hash,
            display_name=entity.display_name,
            status=entity.status.value,
            email_verified_at=entity.email_verified_at,
            failed_login_attempts=entity.failed_login_attempts,
            locked_until=entity.locked_until,
            preferences=dict(entity.preferences),
        )

    async def get_by_id(self, entity_id: UUID) -> User | None:
        stmt = (
            select(UserModel)
            .where(UserModel.id == entity_id)
            .options(selectinload(UserModel.roles))
        )
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def add(self, entity: User) -> User:
        # Does not use the base class's `add()` -> `self._to_entity(model)`
        # here: a freshly created user has no roles yet (only `assign_role`
        # grants any), and `model.roles` on an object that was `add()`-ed
        # and `flush()`-ed but never loaded via a `selectinload(...)` query
        # is a bare lazy-relationship attribute access, which raises
        # `sqlalchemy.exc.MissingGreenlet` under `AsyncSession` regardless
        # of the relationship's configured `lazy` strategy (that strategy
        # only applies to query-time eager loading, not post-flush access).
        # Returning the already-fully-formed input `entity` avoids ever
        # touching that relationship for this path.
        model = self._to_model(entity)
        self._session.add(model)
        await self._session.flush()
        return entity

    async def get_by_email(self, email: str, *, tenant_id: UUID | None) -> User | None:
        stmt = (
            select(UserModel)
            .where(UserModel.email == email, UserModel.tenant_id == tenant_id)
            .options(selectinload(UserModel.roles))
        )
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def email_exists(self, email: str, *, tenant_id: UUID | None) -> bool:
        stmt = select(UserModel.id).where(
            UserModel.email == email, UserModel.tenant_id == tenant_id
        )
        result = await self._session.execute(stmt)
        return result.first() is not None

    async def save(self, entity: User) -> None:
        """Persist mutations to an already-tracked entity (status, lockout, etc.)."""

        model = await self._session.get(UserModel, entity.id)
        if model is None:
            raise ValueError(f"User {entity.id} not found for update")
        model.status = entity.status.value
        model.email_verified_at = entity.email_verified_at
        model.failed_login_attempts = entity.failed_login_attempts
        model.locked_until = entity.locked_until
        model.password_hash = entity.password_hash
        model.display_name = entity.display_name
        model.preferences = dict(entity.preferences)
        await self._session.flush()

    async def assign_role(self, user_id: UUID, role_id: UUID) -> None:
        user_stmt = (
            select(UserModel).where(UserModel.id == user_id).options(selectinload(UserModel.roles))
        )
        user_result = await self._session.execute(user_stmt)
        user_model = user_result.scalar_one()

        role_model = await self._session.get(RoleModel, role_id)
        if role_model is None:
            raise ValueError(f"Role {role_id} not found")

        if role_model not in user_model.roles:
            user_model.roles.append(role_model)
        await self._session.flush()

    async def list_users(
        self, *, tenant_id: UUID | None, limit: int = 20, offset: int = 0
    ) -> list[User]:
        stmt = (
            select(UserModel)
            .where(UserModel.tenant_id == tenant_id)
            .options(selectinload(UserModel.roles))
            .order_by(UserModel.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return [self._to_entity(model) for model in result.scalars().all()]


class RoleRepository(BaseSQLAlchemyRepository[Role, RoleModel], RoleRepositoryPort):
    model_type = RoleModel

    def _to_entity(self, model: RoleModel) -> Role:
        return Role(id=model.id, name=model.name, permissions=frozenset(model.permissions))

    def _to_model(self, entity: Role) -> RoleModel:
        return RoleModel(id=entity.id, name=entity.name, permissions=list(entity.permissions))

    async def get_by_name(self, name: str) -> Role | None:
        result = await self._session.execute(select(RoleModel).where(RoleModel.name == name))
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def list_by_names(self, names: frozenset[str]) -> list[Role]:
        result = await self._session.execute(select(RoleModel).where(RoleModel.name.in_(names)))
        return [self._to_entity(model) for model in result.scalars().all()]


class SessionRepository(BaseSQLAlchemyRepository[Session, SessionModel], SessionRepositoryPort):
    model_type = SessionModel

    def _to_entity(self, model: SessionModel) -> Session:
        return Session(
            id=model.id,
            user_id=model.user_id,
            device_label=model.device_label,
            ip_address=model.ip_address,
            user_agent=model.user_agent,
            last_seen_at=model.last_seen_at,
            revoked_at=model.revoked_at,
            created_at=model.created_at,
            updated_at=model.created_at,
        )

    def _to_model(self, entity: Session) -> SessionModel:
        return SessionModel(
            id=entity.id,
            user_id=entity.user_id,
            device_label=entity.device_label,
            ip_address=entity.ip_address,
            user_agent=entity.user_agent,
            last_seen_at=entity.last_seen_at,
            revoked_at=entity.revoked_at,
        )

    async def save(self, entity: Session) -> None:
        model = await self._session.get(SessionModel, entity.id)
        if model is None:
            raise ValueError(f"Session {entity.id} not found for update")
        model.last_seen_at = entity.last_seen_at
        model.revoked_at = entity.revoked_at
        await self._session.flush()

    async def list_active_for_user(self, user_id: UUID) -> list[Session]:
        stmt = (
            select(SessionModel)
            .where(SessionModel.user_id == user_id, SessionModel.revoked_at.is_(None))
            .order_by(SessionModel.last_seen_at.desc())
        )
        result = await self._session.execute(stmt)
        return [self._to_entity(model) for model in result.scalars().all()]

    async def revoke_all_for_user(self, user_id: UUID) -> list[UUID]:
        active = await self.list_active_for_user(user_id)
        now = utc_now()
        ids: list[UUID] = []
        for session_entity in active:
            model = await self._session.get(SessionModel, session_entity.id)
            if model is not None:
                model.revoked_at = now
                ids.append(session_entity.id)
        await self._session.flush()
        return ids


class RefreshTokenRepository(
    BaseSQLAlchemyRepository[RefreshToken, RefreshTokenModel], RefreshTokenRepositoryPort
):
    model_type = RefreshTokenModel

    def _to_entity(self, model: RefreshTokenModel) -> RefreshToken:
        return RefreshToken(
            id=model.id,
            user_id=model.user_id,
            session_id=model.session_id,
            token_hash=model.token_hash,
            expires_at=model.expires_at,
            revoked=model.revoked,
            created_at=model.created_at,
            updated_at=model.created_at,
        )

    def _to_model(self, entity: RefreshToken) -> RefreshTokenModel:
        return RefreshTokenModel(
            id=entity.id,
            user_id=entity.user_id,
            session_id=entity.session_id,
            token_hash=entity.token_hash,
            expires_at=entity.expires_at,
            revoked=entity.revoked,
        )

    async def get_by_token_hash(self, token_hash: str) -> RefreshToken | None:
        result = await self._session.execute(
            select(RefreshTokenModel).where(RefreshTokenModel.token_hash == token_hash)
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def revoke(self, token_id: UUID) -> None:
        model = await self._session.get(RefreshTokenModel, token_id)
        if model is not None:
            model.revoked = True
        await self._session.flush()

    async def revoke_all_for_session(self, session_id: UUID) -> None:
        result = await self._session.execute(
            select(RefreshTokenModel).where(
                RefreshTokenModel.session_id == session_id,
                RefreshTokenModel.revoked.is_(False),
            )
        )
        for model in result.scalars().all():
            model.revoked = True
        await self._session.flush()


class EmailVerificationTokenRepository(
    BaseSQLAlchemyRepository[EmailVerificationToken, EmailVerificationTokenModel],
    EmailVerificationTokenRepositoryPort,
):
    model_type = EmailVerificationTokenModel

    def _to_entity(self, model: EmailVerificationTokenModel) -> EmailVerificationToken:
        return EmailVerificationToken(
            id=model.id,
            user_id=model.user_id,
            token_hash=model.token_hash,
            expires_at=model.expires_at,
            used_at=model.used_at,
            created_at=model.created_at,
            updated_at=model.created_at,
        )

    def _to_model(self, entity: EmailVerificationToken) -> EmailVerificationTokenModel:
        return EmailVerificationTokenModel(
            id=entity.id,
            user_id=entity.user_id,
            token_hash=entity.token_hash,
            expires_at=entity.expires_at,
            used_at=entity.used_at,
        )

    async def get_by_token_hash(self, token_hash: str) -> EmailVerificationToken | None:
        result = await self._session.execute(
            select(EmailVerificationTokenModel).where(
                EmailVerificationTokenModel.token_hash == token_hash
            )
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def mark_used(self, token_id: UUID, used_at: datetime) -> None:
        model = await self._session.get(EmailVerificationTokenModel, token_id)
        if model is not None:
            model.used_at = used_at
        await self._session.flush()


class PasswordResetTokenRepository(
    BaseSQLAlchemyRepository[PasswordResetToken, PasswordResetTokenModel],
    PasswordResetTokenRepositoryPort,
):
    model_type = PasswordResetTokenModel

    def _to_entity(self, model: PasswordResetTokenModel) -> PasswordResetToken:
        return PasswordResetToken(
            id=model.id,
            user_id=model.user_id,
            token_hash=model.token_hash,
            expires_at=model.expires_at,
            used_at=model.used_at,
            created_at=model.created_at,
            updated_at=model.created_at,
        )

    def _to_model(self, entity: PasswordResetToken) -> PasswordResetTokenModel:
        return PasswordResetTokenModel(
            id=entity.id,
            user_id=entity.user_id,
            token_hash=entity.token_hash,
            expires_at=entity.expires_at,
            used_at=entity.used_at,
        )

    async def get_by_token_hash(self, token_hash: str) -> PasswordResetToken | None:
        result = await self._session.execute(
            select(PasswordResetTokenModel).where(PasswordResetTokenModel.token_hash == token_hash)
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def mark_used(self, token_id: UUID, used_at: datetime) -> None:
        model = await self._session.get(PasswordResetTokenModel, token_id)
        if model is not None:
            model.used_at = used_at
        await self._session.flush()
