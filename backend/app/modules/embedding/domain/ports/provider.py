"""The embedding-provider abstraction (design explanation §2).

Every named provider (OpenAI/Gemini/SentenceTransformers/Ollama) and the
always-available `HashingEmbeddingProvider` floor implement this same
port — application-layer code calls `embed()` and never knows which
concrete provider is behind it.
"""

from abc import ABC, abstractmethod

from app.modules.embedding.domain.enums import EmbeddingProvider


class EmbeddingProviderPort(ABC):
    provider: EmbeddingProvider
    model_id: str
    dimension: int

    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one embedding vector per input text, in the same
        order. Raises `EmbeddingProviderUnavailableError` if the
        provider cannot be reached or isn't configured."""
