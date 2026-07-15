"""In-memory fakes for Feature Flags application-layer unit tests.

`FeatureFlagsUnitOfWork` (infrastructure) is a concrete class, not a
port — the same documented DIP gap Identity's own fakes note — so these
fakes duck-type its surface rather than formally implementing an
interface. Test files are excluded from `mypy --strict` (`pyproject.toml`).
"""

from types import TracebackType
from uuid import UUID

from app.domain.audit_log_entry import AuditLogEntry
from app.domain.ports.feature_flag_port import FeatureFlagPort
from app.modules.feature_flags.domain.entities import FeatureFlag


class FakeFeatureFlagRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, FeatureFlag] = {}

    async def get_by_id(self, entity_id: UUID) -> FeatureFlag | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: FeatureFlag) -> FeatureFlag:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_key(self, key: str) -> FeatureFlag | None:
        return next((f for f in self.by_id.values() if f.key == key), None)

    async def list_all(self) -> list[FeatureFlag]:
        return list(self.by_id.values())

    async def save(self, entity: FeatureFlag) -> None:
        self.by_id[entity.id] = entity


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

    async def list_for_actor(self, actor_id: UUID, *, since=None) -> list[AuditLogEntry]:
        return [e for e in self.entries if e.actor_id == actor_id]


class FakeFeatureFlagsUnitOfWork:
    """Duck-types `FeatureFlagsUnitOfWork`'s surface with in-memory repositories."""

    def __init__(self) -> None:
        self.flags = FakeFeatureFlagRepository()
        self.audit_logs = FakeAuditLogRepository()
        self.committed = False

    async def __aenter__(self) -> "FakeFeatureFlagsUnitOfWork":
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


class FakeFeatureFlagPort(FeatureFlagPort):
    """Records `invalidate()` calls so use-case tests can assert the cache
    was actually invalidated after a mutation, without any real Redis."""

    def __init__(self) -> None:
        self.invalidated_keys: list[str] = []

    async def is_enabled(
        self, flag_key: str, *, default: bool = False, targeting_key: str | None = None
    ) -> bool:
        return default

    async def invalidate(self, flag_key: str) -> None:
        self.invalidated_keys.append(flag_key)
