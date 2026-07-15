"""Redis-backed non-streaming response cache (design explanation §8) —
only cacheable at `temperature == 0`, keyed by a hash of every field
that determines the output deterministically.
"""

import hashlib
import json
from dataclasses import asdict

from redis.asyncio import Redis

from app.modules.llm_gateway.domain.value_objects import (
    LLMGenerationRequest,
    LLMGenerationResponse,
    TokenUsage,
)


def hash_request(model_version_id: str, request: LLMGenerationRequest) -> str:
    payload = json.dumps(
        {
            "model_version_id": model_version_id,
            "messages": [asdict(m) for m in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "response_format": request.response_format.value,
            "tools": [asdict(t) for t in request.tools],
        },
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


class LLMResponseCache:
    def __init__(self, redis_client: Redis, *, ttl_seconds: int) -> None:
        self._redis = redis_client
        self._ttl_seconds = ttl_seconds

    async def get(self, cache_key: str) -> LLMGenerationResponse | None:
        raw = await self._redis.get(f"llm_gateway:response:{cache_key}")
        if raw is None:
            return None
        payload = json.loads(raw)
        return LLMGenerationResponse(
            content=payload["content"],
            finish_reason=payload["finish_reason"],
            usage=TokenUsage(**payload["usage"]),
            provider_response_id=payload.get("provider_response_id"),
        )

    async def set(self, cache_key: str, response: LLMGenerationResponse) -> None:
        payload = {
            "content": response.content,
            "finish_reason": response.finish_reason,
            "usage": asdict(response.usage),
            "provider_response_id": response.provider_response_id,
        }
        await self._redis.set(
            f"llm_gateway:response:{cache_key}", json.dumps(payload), ex=self._ttl_seconds
        )
