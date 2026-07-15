"""Shared, provider-agnostic token-count fallback estimator
(`AI_PLATFORM.md` §5 — a request is never left with a null token
count)."""

from app.modules.llm_gateway.domain.constants import CHARACTERS_PER_TOKEN_ESTIMATE
from app.modules.llm_gateway.domain.value_objects import LLMGenerationRequest, TokenUsage


def estimate_usage(request: LLMGenerationRequest, completion_text: str) -> TokenUsage:
    prompt_chars = sum(len(m.content) for m in request.messages)
    prompt_tokens = max(1, round(prompt_chars / CHARACTERS_PER_TOKEN_ESTIMATE))
    completion_tokens = max(1, round(len(completion_text) / CHARACTERS_PER_TOKEN_ESTIMATE))
    return TokenUsage(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
        estimated=True,
    )
