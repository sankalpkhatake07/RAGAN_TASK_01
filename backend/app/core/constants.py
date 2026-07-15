"""Process-wide constants: header names, defaults, and shared literals.

Centralized here so no module reaches for a magic string when referring to
a well-known header or default (CODING_STANDARDS.md §1 anti-wildcard /
no-magic-values discipline).
"""

from typing import Final

# HTTP headers (API_SPEC.md §1)
HEADER_CORRELATION_ID: Final[str] = "X-Correlation-Id"
HEADER_REQUEST_ID: Final[str] = "X-Request-Id"
HEADER_IDEMPOTENCY_KEY: Final[str] = "Idempotency-Key"
HEADER_RATE_LIMIT_LIMIT: Final[str] = "X-RateLimit-Limit"
HEADER_RATE_LIMIT_REMAINING: Final[str] = "X-RateLimit-Remaining"
HEADER_RATE_LIMIT_RESET: Final[str] = "X-RateLimit-Reset"

# Pagination (API_SPEC.md §1)
DEFAULT_PAGE_LIMIT: Final[int] = 20
MAX_PAGE_LIMIT: Final[int] = 100

# Structured logging context keys (CODING_STANDARDS.md §6)
LOG_KEY_CORRELATION_ID: Final[str] = "correlation_id"
LOG_KEY_REQUEST_ID: Final[str] = "request_id"

# Metrics
METRICS_ENDPOINT_PATH: Final[str] = "/metrics"
