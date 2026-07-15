"""Unit tests for the `FeatureFlag` aggregate's pure domain logic."""

from app.modules.feature_flags.domain.entities import FeatureFlag


def _flag(default_enabled: bool = False) -> FeatureFlag:
    return FeatureFlag(key="rag.reranker_v2", description="x", default_enabled=default_enabled)


def test_evaluate_returns_default_when_no_targeting_key() -> None:
    flag = _flag(default_enabled=True)
    assert flag.evaluate(None) is True


def test_evaluate_returns_default_when_no_matching_assignment() -> None:
    flag = _flag(default_enabled=False)
    flag.upsert_assignment("user-1", True)
    assert flag.evaluate("user-2") is False


def test_evaluate_returns_assignment_override_when_present() -> None:
    flag = _flag(default_enabled=False)
    flag.upsert_assignment("user-1", True)
    assert flag.evaluate("user-1") is True


def test_upsert_assignment_replaces_existing_value_for_same_key() -> None:
    flag = _flag(default_enabled=False)
    flag.upsert_assignment("user-1", True)
    flag.upsert_assignment("user-1", False)

    assert len(flag.assignments) == 1
    assert flag.evaluate("user-1") is False


def test_remove_assignment_falls_back_to_default() -> None:
    flag = _flag(default_enabled=False)
    flag.upsert_assignment("user-1", True)
    flag.remove_assignment("user-1")

    assert flag.assignments == []
    assert flag.evaluate("user-1") is False


def test_update_default_and_description_touch_the_entity() -> None:
    flag = _flag(default_enabled=False)
    original_updated_at = flag.updated_at

    flag.update_default(True)

    assert flag.default_enabled is True
    assert flag.updated_at >= original_updated_at
