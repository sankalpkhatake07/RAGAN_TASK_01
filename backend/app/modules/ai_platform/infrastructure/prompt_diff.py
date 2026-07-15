"""Prompt Diff (design explanation) — real stdlib unified diffing
between two `PromptVersion` bodies, used both by the `/diff` endpoint
and stored on `PromptAuditEntry` when rolling back."""

import difflib


def unified_diff(from_label: str, from_body: str, to_label: str, to_body: str) -> str:
    lines = difflib.unified_diff(
        from_body.splitlines(keepends=True),
        to_body.splitlines(keepends=True),
        fromfile=from_label,
        tofile=to_label,
    )
    return "".join(lines)
