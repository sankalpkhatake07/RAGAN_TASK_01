"""The one contract every provider adapter implements, and the only
shape the rest of the gateway (router/fallback/retry) depends on —
`Goal`: the rest of the application must never communicate with
provider SDKs directly."""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from app.modules.llm_gateway.domain.enums import LLMProviderName
from app.modules.llm_gateway.domain.value_objects import (
    LLMGenerationRequest,
    LLMGenerationResponse,
    LLMStreamChunk,
)


class LLMProviderPort(ABC):
    provider: LLMProviderName

    @abstractmethod
    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        """One non-streaming call. Raises `ProviderRequestFailedError`
        (or a subclass) on any failure — never returns a sentinel."""

    @abstractmethod
    def stream(self, request: LLMGenerationRequest) -> AsyncIterator[LLMStreamChunk]:
        """An async generator (not `async def` at the ABC boundary —
        calling this returns the generator itself, no `await` needed,
        matching every concrete `async def ... yield` implementation)."""
