"""Real Google Gemini adapter — `google-generativeai` is an optional,
lazily imported dependency (`pyproject.toml`'s `llm-providers` group).

Gemini's `contents` API uses `"user"`/`"model"` roles (not
`"assistant"`) and a separate `system_instruction` constructor
parameter rather than a system-role message — `_split_system` below is
this adapter's own mapping onto that shape. Function/tool calling is
not mapped for this adapter — an honest scope limit, documented rather
than silently ignored — `request.tools` is accepted but unused here.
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

_ROLE_MAP = {MessageRole.USER: "user", MessageRole.ASSISTANT: "model", MessageRole.TOOL: "user"}


def _split_system(request: LLMGenerationRequest) -> tuple[str | None, list[dict[str, Any]]]:
    system_parts = [m.content for m in request.messages if m.role == MessageRole.SYSTEM]
    contents = [
        {"role": _ROLE_MAP[m.role], "parts": [m.content]}
        for m in request.messages
        if m.role != MessageRole.SYSTEM
    ]
    return ("\n".join(system_parts) or None, contents)


class GeminiLLMAdapter(LLMProviderPort):
    provider = LLMProviderName.GOOGLE_GEMINI

    def __init__(self, *, api_key: str | None) -> None:
        self._api_key = api_key

    def _build_model(self, model_name: str, system_instruction: str | None) -> Any:
        if not self._api_key:
            raise ProviderRequestFailedError("Gemini API key is not configured")
        try:
            import google.generativeai as genai
        except ImportError as exc:
            raise ProviderRequestFailedError(
                "google-generativeai package is not installed"
            ) from exc
        genai.configure(api_key=self._api_key)
        return genai.GenerativeModel(model_name, system_instruction=system_instruction)

    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        system, contents = _split_system(request)
        model = self._build_model(request.model, system)

        try:
            import google.generativeai as genai

            response = await model.generate_content_async(
                contents=contents,
                generation_config=genai.types.GenerationConfig(
                    temperature=request.temperature, max_output_tokens=request.max_tokens
                ),
            )
        except Exception as exc:  # noqa: BLE001
            raise ProviderRequestFailedError(f"Gemini generate_content call failed: {exc}") from exc

        usage = response.usage_metadata
        finish_reason = str(response.candidates[0].finish_reason) if response.candidates else "stop"
        return LLMGenerationResponse(
            content=response.text,
            finish_reason=finish_reason,
            usage=TokenUsage(
                prompt_tokens=usage.prompt_token_count,
                completion_tokens=usage.candidates_token_count,
                total_tokens=usage.total_token_count,
            ),
        )

    async def stream(self, request: LLMGenerationRequest) -> AsyncIterator[LLMStreamChunk]:
        system, contents = _split_system(request)
        model = self._build_model(request.model, system)

        try:
            import google.generativeai as genai

            response_stream = await model.generate_content_async(
                contents=contents,
                generation_config=genai.types.GenerationConfig(
                    temperature=request.temperature, max_output_tokens=request.max_tokens
                ),
                stream=True,
            )
            async for chunk in response_stream:
                yield LLMStreamChunk(delta_text=chunk.text or "", is_final=False)
            yield LLMStreamChunk(delta_text="", is_final=True, finish_reason="stop")
        except Exception as exc:  # noqa: BLE001
            raise ProviderRequestFailedError(f"Gemini streaming call failed: {exc}") from exc
