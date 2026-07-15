"""Resolves a concrete `EmbeddingProviderPort` adapter for a given
`EmbeddingVersion` — the version record (`provider`/`model_name`/
`dimension`) is the source of truth for *what* to embed with; this
factory is the one place that turns that record into a runnable adapter,
mirroring OCR's `engine_chain.build_engine_chain`.
"""

from app.core.config import Settings
from app.modules.embedding.domain.entities import EmbeddingVersion
from app.modules.embedding.domain.enums import EmbeddingProvider
from app.modules.embedding.domain.ports.provider import EmbeddingProviderPort
from app.modules.embedding.infrastructure.providers.gemini_adapter import GeminiEmbeddingAdapter
from app.modules.embedding.infrastructure.providers.hashing import HashingEmbeddingProvider
from app.modules.embedding.infrastructure.providers.ollama_adapter import OllamaEmbeddingAdapter
from app.modules.embedding.infrastructure.providers.openai_adapter import OpenAIEmbeddingAdapter
from app.modules.embedding.infrastructure.providers.sentence_transformers_adapter import (
    SentenceTransformersEmbeddingAdapter,
)


def build_provider(version: EmbeddingVersion, settings: Settings) -> EmbeddingProviderPort:
    if version.provider == EmbeddingProvider.OPENAI:
        return OpenAIEmbeddingAdapter(
            api_key=settings.embedding_openai_api_key,
            model_id=version.model_name,
            dimension=version.dimension,
        )
    if version.provider == EmbeddingProvider.GEMINI:
        return GeminiEmbeddingAdapter(
            api_key=settings.embedding_gemini_api_key,
            model_id=version.model_name,
            dimension=version.dimension,
        )
    if version.provider == EmbeddingProvider.SENTENCE_TRANSFORMERS:
        return SentenceTransformersEmbeddingAdapter(
            model_id=version.model_name,
            dimension=version.dimension,
            enabled=settings.embedding_sentence_transformers_enabled,
        )
    if version.provider == EmbeddingProvider.OLLAMA:
        return OllamaEmbeddingAdapter(
            base_url=settings.embedding_ollama_base_url,
            model_id=version.model_name,
            dimension=version.dimension,
        )
    return HashingEmbeddingProvider(model_id=version.model_name, dimension=version.dimension)
