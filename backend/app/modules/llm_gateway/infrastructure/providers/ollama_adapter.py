"""Real Ollama adapter — a plain `httpx` HTTP call against a local
Ollama server's `/api/chat` endpoint, no provider SDK (needs no API
key, just reachability — the role Tesseract/`HashingEmbeddingProvider`
play for OCR/embedding: this deployment's local-network default).
Ollama's own usage reporting (`prompt_eval_count`/`eval_count`) can be
absent on some server versions — the token-estimation fallback covers
that gap, never leaving a request with a null token count.
"""

import json
from collections.abc import AsyncIterator

import httpx

from app.modules.llm_gateway.domain.enums import LLMProviderName
from app.modules.llm_gateway.domain.exceptions import ProviderRequestFailedError
from app.modules.llm_gateway.domain.ports.provider import LLMProviderPort
from app.modules.llm_gateway.domain.value_objects import (
    LLMGenerationRequest,
    LLMGenerationResponse,
    LLMStreamChunk,
    TokenUsage,
)
from app.modules.llm_gateway.infrastructure.providers.token_estimation import estimate_usage


class OllamaLLMAdapter(LLMProviderPort):
    provider = LLMProviderName.OLLAMA

    def __init__(self, *, base_url: str, timeout_seconds: float) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds

    def _usage_from_payload(
        self, request: LLMGenerationRequest, content: str, payload: dict[str, object]
    ) -> TokenUsage:
        prompt_count = payload.get("prompt_eval_count")
        completion_count = payload.get("eval_count")
        if isinstance(prompt_count, int) and isinstance(completion_count, int):
            return TokenUsage(
                prompt_tokens=prompt_count,
                completion_tokens=completion_count,
                total_tokens=prompt_count + completion_count,
            )
        return estimate_usage(request, content)

    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        body = {
            "model": request.model,
            "messages": [{"role": m.role.value, "content": m.content} for m in request.messages],
            "stream": False,
            "options": {"temperature": request.temperature},
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                response = await client.post(f"{self._base_url}/api/chat", json=body)
                response.raise_for_status()
                payload = response.json()
        except Exception as exc:  # noqa: BLE001
            raise ProviderRequestFailedError(f"Ollama chat call failed: {exc}") from exc

        content = payload.get("message", {}).get("content", "")
        return LLMGenerationResponse(
            content=content,
            finish_reason="stop" if payload.get("done") else "length",
            usage=self._usage_from_payload(request, content, payload),
        )

    async def stream(self, request: LLMGenerationRequest) -> AsyncIterator[LLMStreamChunk]:
        body = {
            "model": request.model,
            "messages": [{"role": m.role.value, "content": m.content} for m in request.messages],
            "stream": True,
            "options": {"temperature": request.temperature},
        }
        accumulated = ""
        try:
            async with (
                httpx.AsyncClient(timeout=self._timeout_seconds) as client,
                client.stream("POST", f"{self._base_url}/api/chat", json=body) as response,
            ):
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    payload = json.loads(line)
                    delta_text = payload.get("message", {}).get("content", "")
                    accumulated += delta_text
                    is_final = bool(payload.get("done"))
                    yield LLMStreamChunk(
                        delta_text=delta_text,
                        is_final=is_final,
                        finish_reason="stop" if is_final else None,
                        usage=self._usage_from_payload(request, accumulated, payload)
                        if is_final
                        else None,
                    )
        except ProviderRequestFailedError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ProviderRequestFailedError(f"Ollama streaming call failed: {exc}") from exc
