"""Resolves a concrete `LLMProviderPort` adapter for a given provider
name — mirrors `embedding.infrastructure.providers.provider_factory.
build_provider`'s exact shape."""

from app.core.config import Settings
from app.modules.llm_gateway.domain.enums import LLMProviderName
from app.modules.llm_gateway.domain.exceptions import ProviderRequestFailedError
from app.modules.llm_gateway.domain.ports.provider import LLMProviderPort
from app.modules.llm_gateway.infrastructure.providers.anthropic_adapter import AnthropicLLMAdapter
from app.modules.llm_gateway.infrastructure.providers.azure_openai_adapter import (
    AzureOpenAILLMAdapter,
)
from app.modules.llm_gateway.infrastructure.providers.gemini_adapter import GeminiLLMAdapter
from app.modules.llm_gateway.infrastructure.providers.ollama_adapter import OllamaLLMAdapter
from app.modules.llm_gateway.infrastructure.providers.openai_adapter import OpenAILLMAdapter


def build_provider(provider: LLMProviderName, settings: Settings) -> LLMProviderPort:
    if provider == LLMProviderName.OPENAI:
        return OpenAILLMAdapter(
            api_key=settings.llm_gateway_openai_api_key,
            timeout_seconds=settings.llm_gateway_request_timeout_seconds,
        )
    if provider == LLMProviderName.ANTHROPIC:
        return AnthropicLLMAdapter(
            api_key=settings.llm_gateway_anthropic_api_key,
            timeout_seconds=settings.llm_gateway_request_timeout_seconds,
        )
    if provider == LLMProviderName.GOOGLE_GEMINI:
        return GeminiLLMAdapter(api_key=settings.llm_gateway_gemini_api_key)
    if provider == LLMProviderName.AZURE_OPENAI:
        return AzureOpenAILLMAdapter(
            api_key=settings.llm_gateway_azure_openai_api_key,
            azure_endpoint=settings.llm_gateway_azure_openai_endpoint,
            api_version=settings.llm_gateway_azure_openai_api_version,
            timeout_seconds=settings.llm_gateway_request_timeout_seconds,
        )
    if provider == LLMProviderName.OLLAMA:
        return OllamaLLMAdapter(
            base_url=settings.llm_gateway_ollama_base_url,
            timeout_seconds=settings.llm_gateway_request_timeout_seconds,
        )
    raise ProviderRequestFailedError(f"Unknown LLM provider {provider!r}")
