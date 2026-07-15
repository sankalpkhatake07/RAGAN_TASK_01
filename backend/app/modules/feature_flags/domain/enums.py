"""Feature Flags module enums."""

from enum import StrEnum


class AuditAction(StrEnum):
    """Every auditable Feature Flags admin action (SECURITY.md §7), mirroring
    `app.modules.identity.domain.enums.AuditAction`'s stable, append-only
    convention — a value is never renamed or removed once shipped."""

    FLAG_CREATED = "feature_flags.flag_created"
    FLAG_UPDATED = "feature_flags.flag_updated"
    FLAG_ASSIGNMENT_SET = "feature_flags.assignment_set"
    FLAG_ASSIGNMENT_REMOVED = "feature_flags.assignment_removed"
