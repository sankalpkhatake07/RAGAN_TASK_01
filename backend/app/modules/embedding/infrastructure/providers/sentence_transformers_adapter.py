"""Real SentenceTransformers (local model) embeddings adapter —
`sentence-transformers` is an optional, lazily imported dependency (a
multi-GB PyTorch install, same class of dependency as PaddleOCR/EasyOCR),
requiring the model weights to already be downloaded/cached.
"""

import asyncio
from typing import Any

from app.modules.embedding.domain.enums import EmbeddingProvider
from app.modules.embedding.domain.exceptions import EmbeddingProviderUnavailableError
from app.modules.embedding.domain.ports.provider import EmbeddingProviderPort


class SentenceTransformersEmbeddingAdapter(EmbeddingProviderPort):
    provider = EmbeddingProvider.SENTENCE_TRANSFORMERS

    def __init__(
        self, *, model_id: str = "all-MiniLM-L6-v2", dimension: int = 384, enabled: bool = False
    ) -> None:
        self.model_id = model_id
        self.dimension = dimension
        self._enabled = enabled
        self._model: Any = None

    def _load_model(self) -> Any:
        if self._model is not None:
            return self._model
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise EmbeddingProviderUnavailableError(
                "sentence-transformers package is not installed"
            ) from exc

        self._model = SentenceTransformer(self.model_id)
        return self._model

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not self._enabled:
            raise EmbeddingProviderUnavailableError(
                "SentenceTransformers provider is disabled "
                "(EMBEDDING_SENTENCE_TRANSFORMERS_ENABLED=false)"
            )

        try:
            model = await asyncio.to_thread(self._load_model)
            vectors = await asyncio.to_thread(model.encode, texts, convert_to_numpy=True)
        except EmbeddingProviderUnavailableError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise EmbeddingProviderUnavailableError(
                f"SentenceTransformers encode failed: {exc}"
            ) from exc

        return [vector.tolist() for vector in vectors]
