"""Provider-neutral request/response shapes — the one shape every
adapter maps to/from its own SDK's format (design explanation §1)."""

from dataclasses import dataclass, field

from app.modules.llm_gateway.domain.enums import MessageRole, ResponseFormat


@dataclass(frozen=True, slots=True)
class LLMMessage:
    role: MessageRole
    content: str


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    """A function/tool-calling schema, forwarded to the provider's own
    API verbatim — this module never executes a tool call itself."""

    name: str
    description: str
    parameters: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class LLMGenerationRequest:
    messages: tuple[LLMMessage, ...]
    model: str
    temperature: float = 0.7
    max_tokens: int | None = None
    response_format: ResponseFormat = ResponseFormat.TEXT
    tools: tuple[ToolDefinition, ...] = ()

    def __post_init__(self) -> None:
        if not self.messages:
            raise ValueError("LLMGenerationRequest requires at least one message")


@dataclass(frozen=True, slots=True)
class TokenUsage:
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated: bool = False
    """True when computed via the character-based fallback estimator
    rather than read from the provider's own usage payload
    (`AI_PLATFORM.md` §5 — never a null token count)."""


@dataclass(frozen=True, slots=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, object]


@dataclass(frozen=True, slots=True)
class LLMGenerationResponse:
    content: str
    finish_reason: str
    usage: TokenUsage
    tool_calls: tuple[ToolCall, ...] = ()
    provider_response_id: str | None = None


@dataclass(frozen=True, slots=True)
class LLMStreamChunk:
    delta_text: str
    is_final: bool
    finish_reason: str | None = None
    usage: TokenUsage | None = None
    """Populated only on the final chunk, when the provider reports it."""
