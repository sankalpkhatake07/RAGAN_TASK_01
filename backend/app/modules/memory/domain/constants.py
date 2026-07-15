"""Module-private constants for the Memory module.

`CHARACTERS_PER_TOKEN_ESTIMATE` deliberately duplicates the same
provider-agnostic ~4-characters-per-token heuristic `chunking`/
`retrieval` already each define locally, rather than importing a shared
constant across module boundaries (CODING_STANDARDS.md §3) — the same
"duplicate a small module-private value" convention `workflow.
text_heuristics` documented and this codebase has followed since.
"""

from typing import Final

CHARACTERS_PER_TOKEN_ESTIMATE: Final[float] = 4.0
