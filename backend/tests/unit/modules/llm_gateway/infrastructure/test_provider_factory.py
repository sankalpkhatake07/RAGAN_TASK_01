"""Unit tests for `build_provider` — every `LLMProviderName` resolves to
the correct concrete adapter, mirrors `embedding.infrastructure.
providers.provider_factory`'s equivalent test coverage pattern."""

from app.core.config import Settings
from app.modules.llm_gateway.domain.enums import LLMProviderName
from app.modules.llm_gateway.infrastructure.providers.anthropic_adapter import AnthropicLLMAdapter
from app.modules.llm_gateway.infrastructure.providers.azure_openai_adapter import (
    AzureOpenAILLMAdapter,
)
from app.modules.llm_gateway.infrastructure.providers.gemini_adapter import GeminiLLMAdapter
from app.modules.llm_gateway.infrastructure.providers.ollama_adapter import OllamaLLMAdapter
from app.modules.llm_gateway.infrastructure.providers.openai_adapter import OpenAILLMAdapter
from app.modules.llm_gateway.infrastructure.providers.provider_factory import build_provider


def test_build_provider_resolves_every_provider(settings: Settings) -> None:
    expected = {
        LLMProviderName.OPENAI: OpenAILLMAdapter,
        LLMProviderName.ANTHROPIC: AnthropicLLMAdapter,
        LLMProviderName.GOOGLE_GEMINI: GeminiLLMAdapter,
        LLMProviderName.AZURE_OPENAI: AzureOpenAILLMAdapter,
        LLMProviderName.OLLAMA: OllamaLLMAdapter,
    }
    for provider, adapter_type in expected.items():
        assert isinstance(build_provider(provider, settings), adapter_type)
