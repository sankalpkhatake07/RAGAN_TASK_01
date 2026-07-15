"""Real cross-encoder re-ranker — `sentence-transformers` is an optional,
lazily-imported dependency (the `embedding-providers` Poetry group,
already added for `SentenceTransformersEmbeddingAdapter`), same pattern
as every other optional-heavy-ML-dependency adapter in this codebase.
"""

import asyncio
from typing import Any

from app.modules.retrieval.domain.ports.reranker import ReRankerPort


class CrossEncoderReRankerUnavailableError(Exception):
    pass


class CrossEncoderReRanker(ReRankerPort):
    def __init__(
        self, *, model_id: str = "cross-encoder/ms-marco-MiniLM-L-6-v2", enabled: bool = False
    ) -> None:
        self._model_id = model_id
        self._enabled = enabled
        self._model: Any = None

    def _load_model(self) -> Any:
        if self._model is not None:
            return self._model
        try:
            from sentence_transformers import CrossEncoder
        except ImportError as exc:
            raise CrossEncoderReRankerUnavailableError(
                "sentence-transformers package is not installed"
            ) from exc

        self._model = CrossEncoder(self._model_id)
        return self._model

    async def score(self, query_text: str, candidates: list[str]) -> list[float]:
        if not self._enabled or not candidates:
            return [0.0] * len(candidates)

        model = await asyncio.to_thread(self._load_model)
        pairs = [(query_text, candidate) for candidate in candidates]
        scores = await asyncio.to_thread(model.predict, pairs)
        return [float(score) for score in scores]
