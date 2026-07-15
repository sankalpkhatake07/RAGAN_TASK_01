"""Chunking domain constants."""

from typing import Final

CHUNKING_PIPELINE_VERSION: Final[int] = 1
"""Bumped whenever the chunking algorithm changes meaningfully enough
that existing chunks should be considered for re-processing —
`chunk_metadata.processing_version` records which version produced a
given row (design explanation §3's rechunking/versioning support)."""

CHARACTERS_PER_TOKEN_ESTIMATE: Final[float] = 4.0
"""A provider-agnostic heuristic (~4 English characters per token — the
commonly-cited approximation for GPT-family tokenizers, used here purely
as a sizing/budgeting estimate). Not tied to any specific tokenizer
(`tiktoken`, SentencePiece, or otherwise) — a real embedding/LLM milestone
may compute exact token counts per-provider later; this estimate exists
only so chunk sizing has *a* number to target today."""

DEFAULT_MAX_CHUNK_CHARACTERS: Final[int] = 1800
"""~450 estimated tokens — a conservative default leaf-chunk size, well
under typical embedding-model input limits (design explanation §2's
"Adaptive Chunk Size")."""

MIN_VIABLE_CHUNK_CHARACTERS: Final[int] = 40
"""Below this, a trailing fragment is merged into the previous chunk
instead of being emitted as its own near-empty chunk."""

DEFAULT_OVERLAP_RATIO: Final[float] = 0.12
"""Fraction of `DEFAULT_MAX_CHUNK_CHARACTERS` carried over as
sliding-window overlap between consecutive chunks (design explanation
§2's "Configurable Overlap")."""

ATOMIC_CHUNK_TYPES_NEVER_SPLIT: Final[frozenset[str]] = frozenset(
    {"formula", "table", "diagram_reference", "code_block"}
)
"""Chunk types treated as atomic blocks that are never split mid-content,
even if they exceed `DEFAULT_MAX_CHUNK_CHARACTERS` — splitting a formula
or table would destroy its meaning."""
