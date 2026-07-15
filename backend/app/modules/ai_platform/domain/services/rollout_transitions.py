"""Shared rollout state-machine validation.

`ModelVersion` and `PromptVersion` (`app.modules.ai_platform.domain.entities`)
both carry a `RolloutStatus` and both promote through the exact same legal
transitions (`AI_PLATFORM.md` §1/§2 describe one shared lifecycle for both
kinds of registry entry) — centralized here so the two entities' `promote()`
methods can't independently drift on what a legal transition is.
"""

from app.modules.ai_platform.domain.enums import RolloutStatus
from app.modules.ai_platform.domain.exceptions import IllegalRolloutTransitionError

_ALLOWED_TRANSITIONS: dict[RolloutStatus, frozenset[RolloutStatus]] = {
    RolloutStatus.SHADOW: frozenset({RolloutStatus.CANARY}),
    RolloutStatus.CANARY: frozenset({RolloutStatus.ACTIVE, RolloutStatus.DEPRECATED}),
    RolloutStatus.ACTIVE: frozenset({RolloutStatus.DEPRECATED}),
    RolloutStatus.DEPRECATED: frozenset(),
}


def validate_transition(current: RolloutStatus, target: RolloutStatus) -> None:
    """Raise `IllegalRolloutTransitionError` unless `current -> target` is a
    legal forward move in the shared rollout lifecycle."""

    if target not in _ALLOWED_TRANSITIONS[current]:
        raise IllegalRolloutTransitionError(
            f"Cannot transition rollout status from {current.value!r} to {target.value!r}"
        )
