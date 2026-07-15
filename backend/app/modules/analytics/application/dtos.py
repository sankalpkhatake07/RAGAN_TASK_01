"""Analytics response DTOs — one dataclass per named metric
(`API_SPEC.md` §12, Milestone 12). Every field is computed from a real
query against an existing table; nothing here is fabricated.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AnalyticsRequest:
    since_hours: int = 24


@dataclass(frozen=True, slots=True)
class QuestionStatisticsDto:
    total_questions: int


@dataclass(frozen=True, slots=True)
class LLMUsageDto:
    total_requests: int
    cache_hit_count: int
    cache_hit_rate: float
    fallback_count: int
    error_count: int
    total_tokens: int


@dataclass(frozen=True, slots=True)
class CostDashboardDto:
    total_cost_usd: float
    total_tokens: int
    total_requests: int


@dataclass(frozen=True, slots=True)
class LatencyDto:
    llm_average_latency_ms: float
    retrieval_average_latency_ms: float


@dataclass(frozen=True, slots=True)
class OCRAccuracyDto:
    total_jobs: int
    completed_count: int
    degraded_count: int
    failed_count: int
    average_confidence: float | None


@dataclass(frozen=True, slots=True)
class EmbeddingStatisticsDto:
    embedding_version_id: str | None
    collection_name: str | None
    provider: str | None
    points_count: int | None
    vectors_count: int | None


@dataclass(frozen=True, slots=True)
class RetrievalMetricsDto:
    total_searches: int
    cache_hit_rate: float
    average_confidence_score: float


@dataclass(frozen=True, slots=True)
class PromptMetricsDto:
    counts_by_status: dict[str, int]


@dataclass(frozen=True, slots=True)
class MemoryMetricsDto:
    counts_by_type: dict[str, int]


@dataclass(frozen=True, slots=True)
class ResponseQualityDto:
    up_count: int
    down_count: int
    neutral_count: int
    satisfaction_rate: float
