"""Unit tests for `unified_diff` (Prompt Diff)."""

from app.modules.ai_platform.infrastructure.prompt_diff import unified_diff


def test_unified_diff_is_empty_for_identical_bodies() -> None:
    assert unified_diff("v1", "same text", "v2", "same text") == ""


def test_unified_diff_shows_added_and_removed_lines() -> None:
    diff = unified_diff("v1", "line one\nline two\n", "v2", "line one\nline three\n")
    assert "-line two" in diff
    assert "+line three" in diff
    assert "v1" in diff
    assert "v2" in diff
