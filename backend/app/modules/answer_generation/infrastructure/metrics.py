"""Guardrail decision metrics — the same per-module Prometheus
instrumentation pattern `llm_gateway.infrastructure.metrics`/`workflow.
infrastructure.metrics` established. Labels are deliberately low-
cardinality and content-free: `decision`/`category` name the *kind* of
outcome, never the triggering question/answer text or the specific
regex pattern matched (`SECURITY.md` §5c).
"""

from prometheus_client import Counter

GUARDRAIL_DECISIONS_TOTAL = Counter(
    "answer_generation_guardrail_decisions_total",
    "Guardrail pass/block decisions for generated answers",
    ["decision", "category"],
)
