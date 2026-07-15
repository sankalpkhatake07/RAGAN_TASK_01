"""First-deployment operational admin bootstrap (RC-1 Phase 5).

Deliberately not a REST endpoint — a public "create the first admin"
route is itself an attack surface (SECURITY.md has no such endpoint, and
this task does not add one). This use case is invoked only from
`scripts/bootstrap_admin.py`, an operator-run CLI that authenticates to
the database directly, the same trust boundary migrations already run
under.

Idempotent by design: re-running against an existing email either grants
the missing `platform_admin` role to an existing account or is a pure
no-op if that account already has it — safe to include in a deployment
runbook that gets executed more than once.
"""

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.identity.application.dtos import BootstrapAdminRequest, BootstrapAdminResponse
from app.modules.identity.domain.entities import User
from app.modules.identity.domain.enums import AuditAction, RoleName, UserStatus
from app.modules.identity.domain.exceptions import RoleNotFoundError
from app.modules.identity.domain.ports.security import PasswordHasherPort
from app.modules.identity.domain.services.password_policy import PasswordPolicy
from app.modules.identity.domain.value_objects import EmailAddress, PlaintextPassword
from app.modules.identity.infrastructure.unit_of_work import IdentityUnitOfWork
from app.shared.utils.datetime_utils import utc_now

_UNSAFE_DEFAULT_PASSWORDS = frozenset(
    {
        "admin",
        "password",
        "changeme",
        "admin123",
        "password123",
        "study_matrix",
        "study-matrix",
        "administrator",
        "root",
        "letmein",
        "12345678",
    }
)


class BootstrapAdminUseCase(UseCase[BootstrapAdminRequest, BootstrapAdminResponse]):
    def __init__(
        self,
        uow: IdentityUnitOfWork,
        password_hasher: PasswordHasherPort,
        *,
        password_min_length: int,
    ) -> None:
        self._uow = uow
        self._password_hasher = password_hasher
        self._password_min_length = password_min_length
        self._policy = PasswordPolicy()

    async def execute(self, request: BootstrapAdminRequest) -> BootstrapAdminResponse:
        email = EmailAddress(request.email)
        if request.password.strip().lower() in _UNSAFE_DEFAULT_PASSWORDS:
            raise ValueError("Refusing to bootstrap an admin with a known default/unsafe password")
        password = PlaintextPassword(request.password, min_length=self._password_min_length)
        self._policy.validate_for_registration(password, email)

        async with self._uow:
            role = await self._uow.roles.get_by_name(RoleName.PLATFORM_ADMIN.value)
            if role is None:
                raise RoleNotFoundError(
                    f"Role '{RoleName.PLATFORM_ADMIN.value}' does not exist — "
                    "run migrations before bootstrapping an admin"
                )

            existing = await self._uow.users.get_by_email(str(email), tenant_id=request.tenant_id)

            if existing is None:
                user = User(
                    tenant_id=request.tenant_id,
                    email=str(email),
                    password_hash=self._password_hasher.hash(password.value),
                    display_name=request.display_name,
                    status=UserStatus.ACTIVE,
                    email_verified_at=utc_now(),
                )
                await self._uow.users.add(user)
                await self._uow.users.assign_role(user.id, role.id)
                await self._uow.audit_logs.add(
                    AuditLogEntry(
                        tenant_id=request.tenant_id,
                        actor_id=user.id,
                        action=AuditAction.BOOTSTRAP_ADMIN_CREATED.value,
                        target_type="user",
                        target_id=user.id,
                        metadata={"role": RoleName.PLATFORM_ADMIN.value, "mode": "created"},
                    )
                )
                await self._uow.commit()
                return BootstrapAdminResponse(user_id=user.id, user_created=True, role_granted=True)

            if RoleName.PLATFORM_ADMIN.value in existing.role_names:
                # Already bootstrapped — no-op, still commits nothing new.
                return BootstrapAdminResponse(
                    user_id=existing.id, user_created=False, role_granted=False
                )

            await self._uow.users.assign_role(existing.id, role.id)
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=request.tenant_id,
                    actor_id=existing.id,
                    action=AuditAction.BOOTSTRAP_ADMIN_CREATED.value,
                    target_type="user",
                    target_id=existing.id,
                    metadata={"role": RoleName.PLATFORM_ADMIN.value, "mode": "role_granted"},
                )
            )
            await self._uow.commit()
            return BootstrapAdminResponse(
                user_id=existing.id, user_created=False, role_granted=True
            )
