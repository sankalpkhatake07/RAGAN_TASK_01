"""The re-ranker abstraction (design explanation §4).

Both `LexicalOverlapReRanker` (real, dependency-free, always-available
floor) and `CrossEncoderReRanker` (real, optional, lazily-imported
`sentence-transformers` adapter) implement this port — application-layer
code calls `score()` and never knows which concrete re-ranker is behind
it, the same pattern `EmbeddingProviderPort` established.
"""

from abc import ABC, abstractmethod


class ReRankerPort(ABC):
    @abstractmethod
    async def score(self, query_text: str, candidates: list[str]) -> list[float]:
        """Return one relevance score per candidate text, in the same
        order, higher is more relevant. Scores are not required to share
        a scale with any other re-ranker implementation — score fusion
        normalizes before combining."""
