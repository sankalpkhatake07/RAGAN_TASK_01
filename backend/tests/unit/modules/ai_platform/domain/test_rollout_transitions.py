"""Unit tests for the shared rollout state-machine validator."""

import pytest

from app.modules.ai_platform.domain.enums import RolloutStatus
from app.modules.ai_platform.domain.exceptions import IllegalRolloutTransitionError
from app.modules.ai_platform.domain.services.rollout_transitions import validate_transition


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (RolloutStatus.SHADOW, RolloutStatus.CANARY),
        (RolloutStatus.CANARY, RolloutStatus.ACTIVE),
        (RolloutStatus.CANARY, RolloutStatus.DEPRECATED),
        (RolloutStatus.ACTIVE, RolloutStatus.DEPRECATED),
    ],
)
def test_legal_transitions_do_not_raise(current: RolloutStatus, target: RolloutStatus) -> None:
    validate_transition(current, target)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (RolloutStatus.SHADOW, RolloutStatus.ACTIVE),
        (RolloutStatus.SHADOW, RolloutStatus.DEPRECATED),
        (RolloutStatus.CANARY, RolloutStatus.SHADOW),
        (RolloutStatus.ACTIVE, RolloutStatus.SHADOW),
        (RolloutStatus.ACTIVE, RolloutStatus.CANARY),
        (RolloutStatus.DEPRECATED, RolloutStatus.SHADOW),
        (RolloutStatus.DEPRECATED, RolloutStatus.CANARY),
        (RolloutStatus.DEPRECATED, RolloutStatus.ACTIVE),
        (RolloutStatus.SHADOW, RolloutStatus.SHADOW),
        (RolloutStatus.ACTIVE, RolloutStatus.ACTIVE),
    ],
)
def test_illegal_transitions_raise(current: RolloutStatus, target: RolloutStatus) -> None:
    with pytest.raises(IllegalRolloutTransitionError):
        validate_transition(current, target)
