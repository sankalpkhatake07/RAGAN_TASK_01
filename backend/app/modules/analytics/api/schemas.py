from pydantic import BaseModel, ConfigDict


class QuestionStatisticsSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    total_questions: int


class LLMUsageSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    total_requests: int
    cache_hit_count: int
    cache_hit_rate: float
    fallback_count: int
    error_count: int
    total_tokens: int


class CostDashboardSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    total_cost_usd: float
    total_tokens: int
    total_requests: int


class LatencySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    llm_average_latency_ms: float
    retrieval_average_latency_ms: float


class OCRAccuracySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    total_jobs: int
    completed_count: int
    degraded_count: int
    failed_count: int
    average_confidence: float | None


class EmbeddingStatisticsSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    embedding_version_id: str | None
    collection_name: str | None
    provider: str | None
    points_count: int | None
    vectors_count: int | None


class RetrievalMetricsSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    total_searches: int
    cache_hit_rate: float
    average_confidence_score: float


class PromptMetricsSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    counts_by_status: dict[str, int]


class MemoryMetricsSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    counts_by_type: dict[str, int]


class ResponseQualitySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    up_count: int
    down_count: int
    neutral_count: int
    satisfaction_rate: float
