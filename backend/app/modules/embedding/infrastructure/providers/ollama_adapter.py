"""Real Ollama embeddings adapter — calls a local/self-hosted Ollama
server's `/api/embeddings` endpoint over HTTP via `httpx` (already a
core dependency, no optional-group import needed).
"""

import httpx

from app.modules.embedding.domain.enums import EmbeddingProvider
from app.modules.embedding.domain.exceptions import EmbeddingProviderUnavailableError
from app.modules.embedding.domain.ports.provider import EmbeddingProviderPort


class OllamaEmbeddingAdapter(EmbeddingProviderPort):
    provider = EmbeddingProvider.OLLAMA

    def __init__(
        self,
        *,
        base_url: str,
        model_id: str = "nomic-embed-text",
        dimension: int = 768,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self.model_id = model_id
        self.dimension = dimension
        self._timeout_seconds = timeout_seconds

    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
            for text in texts:
                try:
                    response = await client.post(
                        f"{self._base_url}/api/embeddings",
                        json={"model": self.model_id, "prompt": text},
                    )
                    response.raise_for_status()
                except httpx.HTTPError as exc:
                    raise EmbeddingProviderUnavailableError(
                        f"Ollama embeddings call failed: {exc}"
                    ) from exc

                body = response.json()
                vectors.append(list(body["embedding"]))

        return vectors
