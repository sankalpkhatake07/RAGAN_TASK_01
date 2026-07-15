"""Real Google Gemini embeddings adapter — `google-generativeai` is an
optional, lazily imported dependency, same pattern as the OpenAI adapter.
"""

from typing import Any

from app.modules.embedding.domain.enums import EmbeddingProvider
from app.modules.embedding.domain.exceptions import EmbeddingProviderUnavailableError
from app.modules.embedding.domain.ports.provider import EmbeddingProviderPort


class GeminiEmbeddingAdapter(EmbeddingProviderPort):
    provider = EmbeddingProvider.GEMINI

    def __init__(
        self,
        *,
        api_key: str | None,
        model_id: str = "models/text-embedding-004",
        dimension: int = 768,
    ) -> None:
        self._api_key = api_key
        self.model_id = model_id
        self.dimension = dimension

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not self._api_key:
            raise EmbeddingProviderUnavailableError("Gemini API key is not configured")

        try:
            import google.generativeai as genai
        except ImportError as exc:
            raise EmbeddingProviderUnavailableError(
                "google-generativeai package is not installed"
            ) from exc

        genai.configure(api_key=self._api_key)
        module: Any = genai
        try:
            result = await module.embed_content_async(model=self.model_id, content=texts)
        except Exception as exc:  # noqa: BLE001
            raise EmbeddingProviderUnavailableError(
                f"Gemini embeddings call failed: {exc}"
            ) from exc

        return [list(vector) for vector in result["embedding"]]
