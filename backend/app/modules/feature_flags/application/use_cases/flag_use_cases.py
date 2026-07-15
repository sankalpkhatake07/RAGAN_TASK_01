"""Feature Flag admin use cases (`ARCHITECTURE.md` §14, `API_SPEC.md` §11
`/admin/flags`).

Each use case owns exactly one `FeatureFlagsUnitOfWork` transaction and
writes its audit trail inside it (CODING_STANDARDS.md §19), mirroring the
Identity module's established convention. Every mutation also invalidates
the flag's Redis cache entry via `FeatureFlagPort.invalidate()` so an
admin change takes effect immediately rather than waiting out the 30s TTL
(`DATABASE.md` §10) — see `app.domain.ports.feature_flag_port` for the
rationale.
"""

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.domain.ports.feature_flag_port import FeatureFlagPort
from app.modules.feature_flags.application.dtos import (
    AssignmentSummary,
    FeatureFlagSummary,
    RemoveFlagAssignmentRequest,
    SetFlagAssignmentRequest,
    UpsertFeatureFlagRequest,
)
from app.modules.feature_flags.domain.entities import FeatureFlag
from app.modules.feature_flags.domain.enums import AuditAction
from app.modules.feature_flags.domain.exceptions import FeatureFlagNotFoundError
from app.modules.feature_flags.infrastructure.unit_of_work import FeatureFlagsUnitOfWork


def _flag_summary(flag: FeatureFlag) -> FeatureFlagSummary:
    return FeatureFlagSummary(
        id=flag.id,
        key=flag.key,
        description=flag.description,
        default_enabled=flag.default_enabled,
        assignments=[
            AssignmentSummary(targeting_key=a.targeting_key, enabled=a.enabled)
            for a in flag.assignments
        ],
        created_at=flag.created_at,
        updated_at=flag.updated_at,
    )


class UpsertFeatureFlagUseCase(UseCase[UpsertFeatureFlagRequest, FeatureFlagSummary]):
    """Create the flag if `key` is new, otherwise update its description
    and default — an idempotent admin operation, matching `API_SPEC.md`
    §11's `PUT /admin/flags/{key}` semantics."""

    def __init__(self, uow: FeatureFlagsUnitOfWork, feature_flag_port: FeatureFlagPort) -> None:
        self._uow = uow
        self._feature_flag_port = feature_flag_port

    async def execute(self, request: UpsertFeatureFlagRequest) -> FeatureFlagSummary:
        async with self._uow:
            flag = await self._uow.flags.get_by_key(request.key)
            action = AuditAction.FLAG_UPDATED
            if flag is None:
                flag = await self._uow.flags.add(
                    FeatureFlag(
                        key=request.key,
                        description=request.description,
                        default_enabled=request.default_enabled,
                    )
                )
                action = AuditAction.FLAG_CREATED
            else:
                flag.update_description(request.description)
                flag.update_default(request.default_enabled)
                await self._uow.flags.save(flag)

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    actor_id=request.actor_id,
                    action=action.value,
                    target_type="feature_flag",
                    target_id=flag.id,
                    metadata={"key": flag.key, "default_enabled": str(flag.default_enabled)},
                )
            )
            await self._uow.commit()

        await self._feature_flag_port.invalidate(request.key)
        return _flag_summary(flag)


class SetFlagAssignmentUseCase(UseCase[SetFlagAssignmentRequest, FeatureFlagSummary]):
    def __init__(self, uow: FeatureFlagsUnitOfWork, feature_flag_port: FeatureFlagPort) -> None:
        self._uow = uow
        self._feature_flag_port = feature_flag_port

    async def execute(self, request: SetFlagAssignmentRequest) -> FeatureFlagSummary:
        async with self._uow:
            flag = await self._uow.flags.get_by_key(request.key)
            if flag is None:
                raise FeatureFlagNotFoundError(f"Feature flag '{request.key}' not found")

            flag.upsert_assignment(request.targeting_key, request.enabled)
            await self._uow.flags.save(flag)

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    actor_id=request.actor_id,
                    action=AuditAction.FLAG_ASSIGNMENT_SET.value,
                    target_type="feature_flag",
                    target_id=flag.id,
                    metadata={
                        "key": flag.key,
                        "targeting_key": request.targeting_key,
                        "enabled": str(request.enabled),
                    },
                )
            )
            await self._uow.commit()

        await self._feature_flag_port.invalidate(request.key)
        return _flag_summary(flag)


class RemoveFlagAssignmentUseCase(UseCase[RemoveFlagAssignmentRequest, FeatureFlagSummary]):
    def __init__(self, uow: FeatureFlagsUnitOfWork, feature_flag_port: FeatureFlagPort) -> None:
        self._uow = uow
        self._feature_flag_port = feature_flag_port

    async def execute(self, request: RemoveFlagAssignmentRequest) -> FeatureFlagSummary:
        async with self._uow:
            flag = await self._uow.flags.get_by_key(request.key)
            if flag is None:
                raise FeatureFlagNotFoundError(f"Feature flag '{request.key}' not found")

            flag.remove_assignment(request.targeting_key)
            await self._uow.flags.save(flag)

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    actor_id=request.actor_id,
                    action=AuditAction.FLAG_ASSIGNMENT_REMOVED.value,
                    target_type="feature_flag",
                    target_id=flag.id,
                    metadata={"key": flag.key, "targeting_key": request.targeting_key},
                )
            )
            await self._uow.commit()

        await self._feature_flag_port.invalidate(request.key)
        return _flag_summary(flag)


class GetFeatureFlagUseCase(UseCase[str, FeatureFlagSummary]):
    def __init__(self, uow: FeatureFlagsUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: str) -> FeatureFlagSummary:
        async with self._uow:
            flag = await self._uow.flags.get_by_key(request)
            if flag is None:
                raise FeatureFlagNotFoundError(f"Feature flag '{request}' not found")
            return _flag_summary(flag)


class ListFeatureFlagsUseCase(UseCase[None, list[FeatureFlagSummary]]):
    def __init__(self, uow: FeatureFlagsUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: None = None) -> list[FeatureFlagSummary]:
        async with self._uow:
            flags = await self._uow.flags.list_all()
            return [_flag_summary(flag) for flag in flags]
