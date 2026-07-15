"""Real Anthropic Claude adapter — `anthropic` is an optional, lazily
imported dependency (`pyproject.toml`'s `llm-providers` group).

Anthropic's Messages API separates the system prompt from the message
list (unlike OpenAI/Gemini, which both accept it as a regular message
role) — `_split_system` below is this adapter's own mapping of the
provider-neutral `LLMGenerationRequest.messages` onto that shape.
"""

from collections.abc import AsyncIterator
from typing import Any

from app.modules.llm_gateway.domain.enums import LLMProviderName, MessageRole
from app.modules.llm_gateway.domain.exceptions import ProviderRequestFailedError
from app.modules.llm_gateway.domain.ports.provider import LLMProviderPort
from app.modules.llm_gateway.domain.value_objects import (
    LLMGenerationRequest,
    LLMGenerationResponse,
    LLMStreamChunk,
    TokenUsage,
)

_DEFAULT_MAX_TOKENS = 1024


def _split_system(request: LLMGenerationRequest) -> tuple[str | None, list[dict[str, str]]]:
    system_parts = [m.content for m in request.messages if m.role == MessageRole.SYSTEM]
    messages = [
        {"role": m.role.value, "content": m.content}
        for m in request.messages
        if m.role != MessageRole.SYSTEM
    ]
    return ("\n".join(system_parts) or None, messages)


class AnthropicLLMAdapter(LLMProviderPort):
    provider = LLMProviderName.ANTHROPIC

    def __init__(self, *, api_key: str | None, timeout_seconds: float) -> None:
        self._api_key = api_key
        self._timeout_seconds = timeout_seconds

    def _build_client(self) -> Any:
        if not self._api_key:
            raise ProviderRequestFailedError("Anthropic API key is not configured")
        try:
            from anthropic import AsyncAnthropic
        except ImportError as exc:
            raise ProviderRequestFailedError("anthropic package is not installed") from exc
        return AsyncAnthropic(api_key=self._api_key, timeout=self._timeout_seconds)

    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        client = self._build_client()
        system, messages = _split_system(request)

        try:
            response = await client.messages.create(
                model=request.model,
                system=system,
                messages=messages,
                max_tokens=request.max_tokens or _DEFAULT_MAX_TOKENS,
                temperature=request.temperature,
            )
        except Exception as exc:  # noqa: BLE001
            raise ProviderRequestFailedError(f"Anthropic messages call failed: {exc}") from exc

        content = "".join(block.text for block in response.content if block.type == "text")
        return LLMGenerationResponse(
            content=content,
            finish_reason=response.stop_reason or "end_turn",
            usage=TokenUsage(
                prompt_tokens=response.usage.input_tokens,
                completion_tokens=response.usage.output_tokens,
                total_tokens=response.usage.input_tokens + response.usage.output_tokens,
            ),
            provider_response_id=response.id,
        )

    async def stream(self, request: LLMGenerationRequest) -> AsyncIterator[LLMStreamChunk]:
        client = self._build_client()
        system, messages = _split_system(request)

        try:
            async with client.messages.stream(
                model=request.model,
                system=system,
                messages=messages,
                max_tokens=request.max_tokens or _DEFAULT_MAX_TOKENS,
                temperature=request.temperature,
            ) as stream:
                async for text in stream.text_stream:
                    yield LLMStreamChunk(delta_text=text, is_final=False)
                final_message = await stream.get_final_message()
                yield LLMStreamChunk(
                    delta_text="",
                    is_final=True,
                    finish_reason=final_message.stop_reason,
                    usage=TokenUsage(
                        prompt_tokens=final_message.usage.input_tokens,
                        completion_tokens=final_message.usage.output_tokens,
                        total_tokens=final_message.usage.input_tokens
                        + final_message.usage.output_tokens,
                    ),
                )
        except Exception as exc:  # noqa: BLE001
            raise ProviderRequestFailedError(f"Anthropic streaming call failed: {exc}") from exc
