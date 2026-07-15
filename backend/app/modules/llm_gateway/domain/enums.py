"""LLM Gateway module enums."""

from enum import StrEnum


class LLMProviderName(StrEnum):
    """The five supported providers (design explanation's Supported
    Providers list). Matches the free-text `AIModel.provider` string the
    Model Registry already stores — this enum is the gateway's own
    closed, validated view of that same value."""

    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE_GEMINI = "google_gemini"
    AZURE_OPENAI = "azure_openai"
    OLLAMA = "ollama"


class ResponseFormat(StrEnum):
    TEXT = "text"
    JSON = "json"


class MessageRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class RequestStatus(StrEnum):
    """Recorded on every `LLMRequestLog` row — distinguishes a clean
    success from a success reached only after failing over, from a
    total failure."""

    SUCCESS = "success"
    FALLBACK_SUCCESS = "fallback_success"
    ERROR = "error"


class RoutingStrategy(StrEnum):
    """Design explanation §2 — how `ProviderRouter` ranks candidates."""

    MANUAL = "manual"
    CAPABILITY = "capability"
    LATENCY = "latency"
    COST = "cost"
    PRIORITY = "priority"
