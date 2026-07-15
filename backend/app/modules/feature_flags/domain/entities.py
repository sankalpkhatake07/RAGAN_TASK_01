"""Feature Flags domain entities (`ARCHITECTURE.md` §14).

`FeatureFlag` is a true DDD aggregate root: a targeting-key override
(`FlagAssignment`) has no independent existence or lifecycle apart from
its flag, so it is a frozen value object living inside the aggregate,
never its own repository (CODING_STANDARDS.md §14 — one repository per
aggregate root). `FeatureFlag.evaluate()` is pure domain logic — directly
unit-testable without Redis or a database.
"""

from dataclasses import dataclass, field

from app.domain.base_entity import AggregateRoot


@dataclass(frozen=True, slots=True)
class FlagAssignment:
    """A single targeting-key override (`user_id`/`tenant_id`) for a flag."""

    targeting_key: str
    enabled: bool


@dataclass(kw_only=True)
class FeatureFlag(AggregateRoot):
    """A named feature flag with a default and per-targeting-key overrides."""

    key: str
    description: str
    default_enabled: bool = False
    assignments: list[FlagAssignment] = field(default_factory=list)

    def evaluate(self, targeting_key: str | None) -> bool:
        """Resolve this flag's value for `targeting_key`.

        An explicit assignment for the key wins; otherwise the flag's
        default applies. Pure, deterministic domain logic — no I/O.
        """

        if targeting_key is not None:
            for assignment in self.assignments:
                if assignment.targeting_key == targeting_key:
                    return assignment.enabled
        return self.default_enabled

    def update_default(self, default_enabled: bool) -> None:
        self.default_enabled = default_enabled
        self.touch()

    def update_description(self, description: str) -> None:
        self.description = description
        self.touch()

    def upsert_assignment(self, targeting_key: str, enabled: bool) -> None:
        """Add or replace the override for `targeting_key`."""

        self.assignments = [a for a in self.assignments if a.targeting_key != targeting_key]
        self.assignments.append(FlagAssignment(targeting_key=targeting_key, enabled=enabled))
        self.touch()

    def remove_assignment(self, targeting_key: str) -> None:
        self.assignments = [a for a in self.assignments if a.targeting_key != targeting_key]
        self.touch()
