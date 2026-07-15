"""Real OpenAI embeddings adapter — `openai` is an optional, lazily
imported dependency (`pyproject.toml`'s `embedding-providers` group),
same pattern as OCR's PaddleOCR/EasyOCR adapters.
"""

from typing import Any

from app.modules.embedding.domain.enums import EmbeddingProvider
from app.modules.embedding.domain.exceptions import EmbeddingProviderUnavailableError
from app.modules.embedding.domain.ports.provider import EmbeddingProviderPort


class OpenAIEmbeddingAdapter(EmbeddingProviderPort):
    provider = EmbeddingProvider.OPENAI

    def __init__(
        self,
        *,
        api_key: str | None,
        model_id: str = "text-embedding-3-small",
        dimension: int = 1536,
    ) -> None:
        self._api_key = api_key
        self.model_id = model_id
        self.dimension = dimension

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not self._api_key:
            raise EmbeddingProviderUnavailableError("OpenAI API key is not configured")

        try:
            from openai import AsyncOpenAI
        except ImportError as exc:
            raise EmbeddingProviderUnavailableError("openai package is not installed") from exc

        client: Any = AsyncOpenAI(api_key=self._api_key)
        try:
            response = await client.embeddings.create(model=self.model_id, input=texts)
        except Exception as exc:  # noqa: BLE001
            raise EmbeddingProviderUnavailableError(
                f"OpenAI embeddings call failed: {exc}"
            ) from exc

        return [list(item.embedding) for item in response.data]
