"""LLM Gateway domain exceptions."""

from app.domain.exceptions import NotFoundError, UpstreamUnavailableError, ValidationError


class LLMRequestLogNotFoundError(NotFoundError):
    code = "LLM_REQUEST_LOG_NOT_FOUND"


class InvalidGenerationRequestError(ValidationError):
    code = "INVALID_GENERATION_REQUEST"


class ProviderRequestFailedError(UpstreamUnavailableError):
    """A single provider call failed (timeout, non-2xx, malformed
    response). Raised by an adapter; caught by the Retry Engine, which
    retries transient instances of this and lets the Fallback Engine
    advance past a candidate that keeps raising it."""

    code = "PROVIDER_REQUEST_FAILED"


class ProviderCircuitOpenError(UpstreamUnavailableError):
    """Raised when a provider's circuit breaker is open — short-circuits
    straight to the next fallback candidate without attempting a call."""

    code = "PROVIDER_CIRCUIT_OPEN"


class AllProvidersUnavailableError(UpstreamUnavailableError):
    """Every candidate in the fallback chain failed or had an open
    circuit — a real terminal failure, not a silent empty response."""

    code = "ALL_PROVIDERS_UNAVAILABLE"


class NoRoutingCandidateError(NotFoundError):
    """Raised when the router finds zero active model versions matching
    the request's capability/routing constraints, before any provider
    call is even attempted."""

    code = "NO_ROUTING_CANDIDATE"
