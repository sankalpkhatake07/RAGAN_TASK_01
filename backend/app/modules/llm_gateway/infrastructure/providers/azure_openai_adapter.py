"""Real Azure OpenAI adapter — reuses the `openai` package's
`AsyncAzureOpenAI` client (same SDK as `OpenAILLMAdapter`, a different
client class and endpoint shape), `pyproject.toml`'s `llm-providers`
group. `request.model` is treated as the Azure *deployment name*, not a
base-model identifier — Azure's own API distinction, not this adapter's
invention.
"""

from collections.abc import AsyncIterator
from typing import Any

from app.modules.llm_gateway.domain.enums import LLMProviderName, ResponseFormat
from app.modules.llm_gateway.domain.exceptions import ProviderRequestFailedError
from app.modules.llm_gateway.domain.ports.provider import LLMProviderPort
from app.modules.llm_gateway.domain.value_objects import (
    LLMGenerationRequest,
    LLMGenerationResponse,
    LLMStreamChunk,
    TokenUsage,
)


class AzureOpenAILLMAdapter(LLMProviderPort):
    provider = LLMProviderName.AZURE_OPENAI

    def __init__(
        self,
        *,
        api_key: str | None,
        azure_endpoint: str | None,
        api_version: str,
        timeout_seconds: float,
    ) -> None:
        self._api_key = api_key
        self._azure_endpoint = azure_endpoint
        self._api_version = api_version
        self._timeout_seconds = timeout_seconds

    def _build_client(self) -> Any:
        if not self._api_key or not self._azure_endpoint:
            raise ProviderRequestFailedError("Azure OpenAI is not fully configured")
        try:
            from openai import AsyncAzureOpenAI
        except ImportError as exc:
            raise ProviderRequestFailedError("openai package is not installed") from exc
        return AsyncAzureOpenAI(
            api_key=self._api_key,
            azure_endpoint=self._azure_endpoint,
            api_version=self._api_version,
            timeout=self._timeout_seconds,
        )

    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        client = self._build_client()
        kwargs: dict[str, Any] = {
            "model": request.model,
            "messages": [{"role": m.role.value, "content": m.content} for m in request.messages],
            "temperature": request.temperature,
        }
        if request.max_tokens is not None:
            kwargs["max_tokens"] = request.max_tokens
        if request.response_format == ResponseFormat.JSON:
            kwargs["response_format"] = {"type": "json_object"}

        try:
            response = await client.chat.completions.create(**kwargs)
        except Exception as exc:  # noqa: BLE001
            raise ProviderRequestFailedError(f"Azure OpenAI chat completion failed: {exc}") from exc

        choice = response.choices[0]
        usage = response.usage
        return LLMGenerationResponse(
            content=choice.message.content or "",
            finish_reason=choice.finish_reason or "stop",
            usage=TokenUsage(
                prompt_tokens=usage.prompt_tokens,
                completion_tokens=usage.completion_tokens,
                total_tokens=usage.total_tokens,
            ),
            provider_response_id=response.id,
        )

    async def stream(self, request: LLMGenerationRequest) -> AsyncIterator[LLMStreamChunk]:
        client = self._build_client()
        kwargs: dict[str, Any] = {
            "model": request.model,
            "messages": [{"role": m.role.value, "content": m.content} for m in request.messages],
            "temperature": request.temperature,
            "stream": True,
        }
        if request.max_tokens is not None:
            kwargs["max_tokens"] = request.max_tokens

        try:
            stream = await client.chat.completions.create(**kwargs)
            async for chunk in stream:
                delta = chunk.choices[0].delta if chunk.choices else None
                delta_text = delta.content if delta and delta.content else ""
                finish_reason = chunk.choices[0].finish_reason if chunk.choices else None
                yield LLMStreamChunk(
                    delta_text=delta_text,
                    is_final=finish_reason is not None,
                    finish_reason=finish_reason,
                )
        except Exception as exc:  # noqa: BLE001
            raise ProviderRequestFailedError(f"Azure OpenAI streaming call failed: {exc}") from exc
