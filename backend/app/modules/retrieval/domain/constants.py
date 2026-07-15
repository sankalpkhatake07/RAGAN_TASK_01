"""Retrieval module constants."""

from typing import Final

RRF_K: Final[int] = 60
"""Standard Reciprocal Rank Fusion constant (`score = Σ 1/(k + rank)`) —
60 is the value used in the original RRF paper and most production
hybrid-search implementations; higher values flatten the influence of
rank position, lower values sharpen it."""

DEFAULT_DENSE_CANDIDATE_LIMIT: Final[int] = 50
DEFAULT_SPARSE_CANDIDATE_LIMIT: Final[int] = 50
DEFAULT_TOP_K: Final[int] = 10

DEFAULT_RRF_WEIGHT: Final[float] = 0.5
DEFAULT_RERANK_WEIGHT: Final[float] = 0.5
"""Final score = `RRF_WEIGHT * normalized_rrf_score + RERANK_WEIGHT *
rerank_score` — both `Settings`-configurable."""

DEFAULT_SIMILARITY_THRESHOLD: Final[float] = 0.0
"""Results with a final score below this are dropped. Zero by default
(no filtering) since the score scale depends on which re-ranker is
active; deployments tune this per their actual score distribution."""

DEFAULT_CONTEXT_TOKEN_BUDGET: Final[int] = 3000
CHARACTERS_PER_TOKEN_ESTIMATE: Final[float] = 4.0
"""Same provider-agnostic heuristic `app.modules.chunking` already uses
— kept as a local constant rather than a cross-module import, since it's
a generic estimation constant, not a chunking-specific concept."""
