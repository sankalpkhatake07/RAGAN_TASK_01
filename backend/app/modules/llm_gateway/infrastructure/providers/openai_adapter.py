"""Real OpenAI chat-completions adapter — `openai` is an optional,
lazily imported dependency (`pyproject.toml`'s `llm-providers` group),
same pattern as `embedding`'s `OpenAIEmbeddingAdapter`.
"""

import json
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
    ToolCall,
)


def _to_openai_messages(request: LLMGenerationRequest) -> list[dict[str, str]]:
    return [{"role": m.role.value, "content": m.content} for m in request.messages]


def _to_openai_tools(request: LLMGenerationRequest) -> list[dict[str, Any]] | None:
    if not request.tools:
        return None
    return [
        {
            "type": "function",
            "function": {"name": t.name, "description": t.description, "parameters": t.parameters},
        }
        for t in request.tools
    ]


class OpenAILLMAdapter(LLMProviderPort):
    provider = LLMProviderName.OPENAI

    def __init__(self, *, api_key: str | None, timeout_seconds: float) -> None:
        self._api_key = api_key
        self._timeout_seconds = timeout_seconds

    def _build_client(self) -> Any:
        if not self._api_key:
            raise ProviderRequestFailedError("OpenAI API key is not configured")
        try:
            from openai import AsyncOpenAI
        except ImportError as exc:
            raise ProviderRequestFailedError("openai package is not installed") from exc
        return AsyncOpenAI(api_key=self._api_key, timeout=self._timeout_seconds)

    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        client = self._build_client()
        kwargs: dict[str, Any] = {
            "model": request.model,
            "messages": _to_openai_messages(request),
            "temperature": request.temperature,
        }
        if request.max_tokens is not None:
            kwargs["max_tokens"] = request.max_tokens
        if request.response_format == ResponseFormat.JSON:
            kwargs["response_format"] = {"type": "json_object"}
        tools = _to_openai_tools(request)
        if tools:
            kwargs["tools"] = tools

        try:
            response = await client.chat.completions.create(**kwargs)
        except Exception as exc:  # noqa: BLE001
            raise ProviderRequestFailedError(f"OpenAI chat completion failed: {exc}") from exc

        choice = response.choices[0]
        usage = response.usage
        tool_calls = tuple(
            ToolCall(
                id=tc.id,
                name=tc.function.name,
                arguments=json.loads(tc.function.arguments) if tc.function.arguments else {},
            )
            for tc in (choice.message.tool_calls or [])
        )
        return LLMGenerationResponse(
            content=choice.message.content or "",
            finish_reason=choice.finish_reason or "stop",
            usage=TokenUsage(
                prompt_tokens=usage.prompt_tokens,
                completion_tokens=usage.completion_tokens,
                total_tokens=usage.total_tokens,
            ),
            tool_calls=tool_calls,
            provider_response_id=response.id,
        )

    async def stream(self, request: LLMGenerationRequest) -> AsyncIterator[LLMStreamChunk]:
        client = self._build_client()
        kwargs: dict[str, Any] = {
            "model": request.model,
            "messages": _to_openai_messages(request),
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
            raise ProviderRequestFailedError(f"OpenAI streaming call failed: {exc}") from exc
