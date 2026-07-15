"""LLM Gateway module constants."""

from typing import Final

GENERATION_CAPABILITY_TAG: Final[str] = "generation"
"""Mirrors `app.modules.workflow.domain.constants.GENERATION_CAPABILITY_TAG`
— duplicated locally rather than cross-module-imported, the same
"small provider-agnostic constant, local duplication over a cross-module
import" convention `retrieval`/`chunking` already established for
`CHARACTERS_PER_TOKEN_ESTIMATE`."""

CHARACTERS_PER_TOKEN_ESTIMATE: Final[float] = 4.0
"""The character-count-based token estimator used as a fallback when a
provider's usage payload doesn't report token counts (Ollama, on some
versions) — never leaves a request with a null token count
(`AI_PLATFORM.md` §5's stated invariant)."""

DEFAULT_MAX_RETRIES: Final[int] = 2
DEFAULT_MAX_FALLBACK_ATTEMPTS: Final[int] = 3
DEFAULT_CIRCUIT_BREAKER_FAILURE_THRESHOLD: Final[int] = 5
DEFAULT_CIRCUIT_BREAKER_COOLDOWN_SECONDS: Final[int] = 60
DEFAULT_CACHE_TTL_SECONDS: Final[int] = 300
DEFAULT_REQUEST_TIMEOUT_SECONDS: Final[float] = 30.0

CACHEABLE_TEMPERATURE: Final[float] = 0.0
"""Only requests at temperature 0 are cached — a nonzero temperature
makes a cached "random" response semantically wrong (design
explanation §8)."""
