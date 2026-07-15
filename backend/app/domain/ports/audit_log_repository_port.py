"""Audit log repository port.

Relocated from `app.modules.identity` in Milestone 3 (see
`app.domain.audit_log_entry` for the full rationale) — foundation-owned so
every module's Unit of Work can expose an `.audit_logs` property backed by
the same concrete repository/table, satisfying CODING_STANDARDS.md §19
("every admin-mutating endpoint must produce an audit log entry ... as
part of its use case") without any module importing another module's
infrastructure directly.
"""

from abc import abstractmethod
from datetime import datetime
from uuid import UUID

from app.domain.audit_log_entry import AuditLogEntry
from app.domain.ports.repository import RepositoryPort


class AuditLogRepositoryPort(RepositoryPort[AuditLogEntry]):
    @abstractmethod
    async def list_for_actor(
        self, actor_id: UUID, *, since: datetime | None = None
    ) -> list[AuditLogEntry]:
        """Return audit entries for a given actor, newest first."""
