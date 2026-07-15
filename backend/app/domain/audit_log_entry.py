"""The platform-wide audit log entity.

Relocated from `app.modules.identity` in Milestone 3: `DATABASE.md` §7
documents `audit_logs` as a single, shared, append-only table for every
admin-mutating action platform-wide (not an Identity-owned concept), and
`ARCHITECTURE.md` §3's module-boundary table never lists `audit_logs`
under Identity's "Data Owned" column — this module's location now matches
that already-approved architecture. The relocation is behavior-preserving:
same table, same columns; only the owning Python module changed, so that
a second module (`app.modules.ai_platform`, `app.modules.feature_flags`)
can depend on it without importing another module's internals
(CODING_STANDARDS.md §3).
"""

from dataclasses import dataclass, field
from uuid import UUID

from app.domain.base_entity import BaseEntity


@dataclass(kw_only=True)
class AuditLogEntry(BaseEntity):
    """An immutable record of an admin-mutating or security-relevant event
    (SECURITY.md §7). Never updated after creation — the repository only
    ever inserts these."""

    tenant_id: UUID | None = None
    actor_id: UUID | None = None
    action: str
    target_type: str
    target_id: UUID | None = None
    metadata: dict[str, str] = field(default_factory=dict)
