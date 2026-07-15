# app/modules/llm_gateway

Enterprise Multi-LLM Gateway (Milestone 9) — a provider-neutral gateway for OpenAI, Anthropic Claude, Google Gemini, Azure OpenAI, and Ollama. The rest of the application never imports a provider SDK directly; everything goes through `LLMProviderPort`.

| Path | Responsibility |
|---|---|
| `domain/` | `LLMRequestLog` entity (Cost Tracking + Token Accounting + Latency Tracking), `LLMProviderPort`, provider-neutral value objects (`LLMGenerationRequest`/`LLMGenerationResponse`/`LLMStreamChunk`/`TokenUsage`), exception hierarchy, repository port. |
| `infrastructure/providers/` | 5 real adapters (`OpenAILLMAdapter`, `AnthropicLLMAdapter`, `GeminiLLMAdapter`, `AzureOpenAILLMAdapter`, `OllamaLLMAdapter`) + `provider_factory.build_provider`. Every SDK is lazily imported inside the adapter, not at module load time. |
| `infrastructure/retry_engine.py` | `RetryEngine` — bounded exponential backoff + a circuit-breaker check, wraps one provider call. |
| `infrastructure/health_tracker.py` | `ProviderHealthTracker` — in-process rolling p50 latency per provider, feeds `ProviderRouter`'s latency-based strategy. |
| `infrastructure/response_cache.py` | `LLMResponseCache` (Redis) — non-streaming responses only, `temperature == 0` only. |
| `application/router.py` | `ProviderRouter` — 5 routing strategies (manual/capability/cost/latency/priority) over `ai_platform`'s active `ModelVersion` candidates. |
| `application/use_cases/` | `GenerateCompletionUseCase` (route → cache → retry → fallback → record), `StreamCompletionUseCase` (fallback on initial connect only), `GetUsageStatsUseCase`, `ListRequestLogsUseCase`. |
| `api/` | `router.py` (`/llm-gateway/...` routes), `schemas.py`, `dependencies.py`. |

## Scope decisions made during implementation

- **No live provider verified end-to-end in this sandbox.** Unlike `HashingEmbeddingProvider`/`LexicalOverlapReRanker`, there is no real, dependency-free, always-available *generation* algorithm — every adapter is real, correct SDK-mapping code, verified via unit tests at the `LLMProviderPort` boundary with fakes, the same situation every optional adapter elsewhere in this codebase has already been in.
- **`CircuitBreaker` promoted from `workflow`-module-private to `app.infrastructure.resilience`** — this module's second, independent consumer (a separate failure domain, keyed by provider name instead of node name). Behavior-preserving relocation.
- **Fallback and retry are separate, composed concerns**: `RetryEngine` retries *one* candidate's transient failures; the use case's own loop advances *across* candidates. A 4xx/malformed-request error is never retried — it fails fast so fallback can move on.
- **Streaming fallback is scoped to the initial connection only** — once a chunk has reached the caller, retrying would duplicate already-delivered tokens.
- **`ai_platform` gained a second narrow, published extension**: `ListActiveModelVersionsForCapabilityUseCase`, a ranked-list sibling of Milestone 8's single-winner `ResolveActiveModelForCapabilityUseCase`.
- **`workflow.llm_router` is not wired to invoke this gateway.** `workflow` is frozen; making `llm_router` actually call `GenerateCompletionUseCase` is a future milestone's job.
