"""Provider Metrics (design explanation) — per-provider Prometheus
instrumentation, the same pattern `workflow.infrastructure.metrics`
established for per-node instrumentation."""

from prometheus_client import Counter, Histogram

LLM_REQUEST_DURATION_SECONDS = Histogram(
    "llm_gateway_request_duration_seconds",
    "LLM Gateway provider call duration in seconds",
    ["provider", "outcome"],
)

LLM_REQUESTS_TOTAL = Counter(
    "llm_gateway_requests_total",
    "Total LLM Gateway generation requests",
    ["provider", "outcome"],
)

LLM_CACHE_TOTAL = Counter(
    "llm_gateway_cache_total",
    "LLM Gateway response cache lookups",
    ["outcome"],
)

LLM_TOKENS_TOTAL = Counter(
    "llm_gateway_tokens_total",
    "Total tokens processed by the LLM Gateway",
    ["provider", "token_type"],
)
