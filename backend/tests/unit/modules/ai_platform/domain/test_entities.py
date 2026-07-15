"""Unit tests for AI Platform domain entities' pure state-transition logic."""

from decimal import Decimal
from uuid import uuid4

import pytest

from app.modules.ai_platform.domain.entities import ModelVersion, PromptVersion
from app.modules.ai_platform.domain.enums import ApprovalStatus, RolloutStatus
from app.modules.ai_platform.domain.exceptions import (
    IllegalRolloutTransitionError,
    PromptVersionAlreadyDecidedError,
    PromptVersionNotApprovedError,
    PromptVersionNotRollbackableError,
)


def _model_version(status: RolloutStatus = RolloutStatus.SHADOW) -> ModelVersion:
    return ModelVersion(
        model_id=uuid4(),
        version_label="v1",
        cost_per_1k_tokens=Decimal("0.01"),
        status=status,
    )


def _prompt_version(
    status: RolloutStatus = RolloutStatus.SHADOW,
    approval_status: ApprovalStatus = ApprovalStatus.PENDING,
) -> PromptVersion:
    return PromptVersion(
        template_id=uuid4(),
        version_label="v1",
        body="Answer the question using only the provided context.",
        status=status,
        approval_status=approval_status,
    )


def test_new_model_version_starts_shadow() -> None:
    version = _model_version()
    assert version.status == RolloutStatus.SHADOW
    assert version.promoted_at is None


def test_model_version_promote_advances_status_and_sets_promoted_at() -> None:
    version = _model_version()
    version.promote(RolloutStatus.CANARY)
    assert version.status == RolloutStatus.CANARY
    assert version.promoted_at is not None


def test_model_version_promote_rejects_illegal_transition() -> None:
    version = _model_version()
    with pytest.raises(IllegalRolloutTransitionError):
        version.promote(RolloutStatus.ACTIVE)
    assert version.status == RolloutStatus.SHADOW


def test_new_prompt_version_starts_shadow() -> None:
    version = _prompt_version()
    assert version.status == RolloutStatus.SHADOW
    assert version.promoted_at is None


def test_prompt_version_promote_advances_status_and_sets_promoted_at() -> None:
    version = _prompt_version(status=RolloutStatus.CANARY, approval_status=ApprovalStatus.APPROVED)
    version.promote(RolloutStatus.ACTIVE)
    assert version.status == RolloutStatus.ACTIVE
    assert version.promoted_at is not None


def test_prompt_version_promote_rejects_illegal_transition() -> None:
    version = _prompt_version(
        status=RolloutStatus.DEPRECATED, approval_status=ApprovalStatus.APPROVED
    )
    with pytest.raises(IllegalRolloutTransitionError):
        version.promote(RolloutStatus.ACTIVE)
    assert version.status == RolloutStatus.DEPRECATED


def test_prompt_version_promote_to_active_requires_approval() -> None:
    version = _prompt_version(status=RolloutStatus.CANARY)
    with pytest.raises(PromptVersionNotApprovedError):
        version.promote(RolloutStatus.ACTIVE)
    assert version.status == RolloutStatus.CANARY


def test_prompt_version_approve_then_promote_succeeds() -> None:
    version = _prompt_version(status=RolloutStatus.CANARY)
    actor_id = uuid4()
    version.approve(actor_id)
    assert version.approval_status == ApprovalStatus.APPROVED
    assert version.approved_by == actor_id
    version.promote(RolloutStatus.ACTIVE)
    assert version.status == RolloutStatus.ACTIVE


def test_prompt_version_reject_then_approve_raises() -> None:
    version = _prompt_version(status=RolloutStatus.CANARY)
    version.reject(uuid4())
    with pytest.raises(PromptVersionAlreadyDecidedError):
        version.approve(uuid4())


def test_prompt_version_rollback_activate_from_deprecated() -> None:
    version = _prompt_version(status=RolloutStatus.DEPRECATED)
    version.rollback_activate()
    assert version.status == RolloutStatus.ACTIVE


def test_prompt_version_rollback_activate_rejects_non_deprecated() -> None:
    version = _prompt_version(status=RolloutStatus.CANARY)
    with pytest.raises(PromptVersionNotRollbackableError):
        version.rollback_activate()
