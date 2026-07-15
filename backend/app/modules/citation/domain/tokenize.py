"""Module-private tokenizer — deliberately duplicates the same lowercase
alnum pattern `retrieval.infrastructure.rerankers.lexical_overlap` and
`workflow.infrastructure.text_heuristics` each already define locally
(CODING_STANDARDS.md §3's "duplicate a small module-private value"
convention, not a shared import across module boundaries).
"""

import re

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> set[str]:
    return set(_TOKEN_PATTERN.findall(text.lower()))
