"""Application configuration loaded from environment variables.

Per CODING_STANDARDS.md §7, all configuration flows through environment
variables validated at process startup (fail fast on missing/invalid
config) rather than hardcoded values or lazily-read env lookups scattered
through the codebase.
"""

from enum import StrEnum
from functools import lru_cache

from pydantic import AnyHttpUrl, Field, PostgresDsn, RedisDsn, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    """Deployment environment discriminator."""

    LOCAL = "local"
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class ObjectStorageBackend(StrEnum):
    """Which `ObjectStoragePort` adapter the container wires up
    (`ARCHITECTURE.md` §21) — self-hosted-friendly local disk by default,
    S3-compatible (AWS S3/MinIO/R2) for cloud deployments."""

    LOCAL = "local"
    S3 = "s3"


class Settings(BaseSettings):
    """Process-wide configuration, validated once at startup.

    Every field is explicit and typed; there is no implicit fallback to
    reading `os.environ` elsewhere in the codebase (CODING_STANDARDS.md §7).
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="forbid",
    )

    # Application identity
    app_env: Environment = Environment.LOCAL
    app_name: str = "study-matrix-backend"
    app_version: str = "0.1.0"
    debug: bool = False

    # Logging
    log_level: str = "INFO"
    log_json: bool = True

    # API
    api_v1_prefix: str = "/api/v1"
    cors_allowed_origins: list[str] = Field(default_factory=list)

    # Database
    database_url: PostgresDsn
    database_pool_size: int = Field(default=10, ge=1, le=100)
    database_max_overflow: int = Field(default=5, ge=0, le=100)
    database_statement_cache_size: int = Field(default=0, ge=0)
    database_echo: bool = False

    # Redis
    redis_url: RedisDsn

    # Qdrant
    qdrant_url: AnyHttpUrl
    qdrant_api_key: str | None = None

    # Rate limiting (interface + in-memory default adapter; see ARCHITECTURE.md §14/§17)
    rate_limit_enabled: bool = True
    rate_limit_default_max_requests: int = Field(default=100, ge=1)
    rate_limit_default_window_seconds: int = Field(default=60, ge=1)

    # Feature flags (ARCHITECTURE.md §14, DATABASE.md §10 — `flag:{flag_key}`)
    feature_flag_cache_ttl_seconds: int = Field(default=30, ge=1)

    # Observability
    otel_enabled: bool = False
    otel_exporter_otlp_endpoint: str = "http://localhost:4317"
    otel_service_name: str = "study-matrix-backend"
    prometheus_enabled: bool = True

    # Identity & Access — JWT (SECURITY.md §1: RS256, asymmetric)
    jwt_private_key: str
    jwt_public_key: str
    jwt_key_id: str = "default"
    jwt_issuer: str = "study-matrix"
    jwt_access_token_ttl_seconds: int = Field(default=900, ge=60)

    # Identity & Access — refresh tokens / session lifecycle
    refresh_token_ttl_days: int = Field(default=30, ge=1)
    session_absolute_ttl_days: int = Field(default=90, ge=1)

    # Identity & Access — password policy (OWASP ASVS v4 §2.1.1)
    password_min_length: int = Field(default=12, ge=8)

    # Identity & Access — account lockout / brute-force protection
    account_lockout_max_attempts: int = Field(default=5, ge=1)
    account_lockout_duration_minutes: int = Field(default=15, ge=1)

    # Identity & Access — login rate limiting (API_SPEC.md §2)
    login_rate_limit_per_ip_per_minute: int = Field(default=10, ge=1)
    login_rate_limit_per_email_per_minute: int = Field(default=5, ge=1)

    # Identity & Access — verification/reset token lifetimes
    email_verification_token_ttl_hours: int = Field(default=48, ge=1)
    password_reset_token_ttl_hours: int = Field(default=1, ge=1)

    # Object Storage (ARCHITECTURE.md §21) — Milestone 4
    object_storage_backend: ObjectStorageBackend = ObjectStorageBackend.LOCAL
    object_storage_local_root: str = "./var/object-storage"
    object_storage_local_base_url: str = "/api/v1/files"
    object_storage_local_url_signing_secret: str = "dev-only-insecure-local-signing-secret"
    object_storage_signed_url_ttl_seconds: int = Field(default=900, ge=1)
    object_storage_s3_bucket: str = "study-matrix-dev"
    object_storage_s3_region: str = "us-east-1"
    object_storage_s3_endpoint_url: str | None = None
    object_storage_s3_access_key_id: str | None = None
    object_storage_s3_secret_access_key: str | None = None

    # OCR (Milestone 4)
    ocr_max_upload_size_mb: int = Field(default=15, ge=1)
    ocr_min_resolution_px: int = Field(default=200, ge=1)
    ocr_max_parallel_pages: int = Field(default=4, ge=1)
    ocr_engine_timeout_seconds: int = Field(default=30, ge=1)
    ocr_low_confidence_threshold: float = Field(default=0.75, ge=0.0, le=1.0)
    ocr_max_retries: int = Field(default=3, ge=0)
    ocr_rate_limit_per_user_per_minute: int = Field(default=30, ge=1)
    ocr_paddleocr_enabled: bool = False
    ocr_easyocr_enabled: bool = False

    # Chunking (Milestone 5)
    chunking_max_chunk_characters: int = Field(default=1800, ge=100)
    chunking_overlap_ratio: float = Field(default=0.12, ge=0.0, le=0.9)
    chunking_max_retries: int = Field(default=3, ge=0)
    chunking_rate_limit_per_user_per_minute: int = Field(default=30, ge=1)

    # Embedding (Milestone 6)
    embedding_default_provider: str = "hashing"
    embedding_default_model_id: str = "hashing-trick-v1"
    embedding_default_dimension: int = Field(default=384, ge=1)
    embedding_batch_size: int = Field(default=32, ge=1)
    embedding_max_retries: int = Field(default=3, ge=0)
    embedding_rate_limit_per_user_per_minute: int = Field(default=30, ge=1)
    embedding_cache_ttl_seconds: int = Field(default=86400, ge=1)
    embedding_openai_api_key: str | None = None
    embedding_gemini_api_key: str | None = None
    embedding_sentence_transformers_enabled: bool = False
    embedding_ollama_base_url: str = "http://localhost:11434"

    # Retrieval (Milestone 7)
    retrieval_dense_candidate_limit: int = Field(default=50, ge=1)
    retrieval_sparse_candidate_limit: int = Field(default=50, ge=1)
    retrieval_rrf_weight: float = Field(default=0.5, ge=0.0, le=1.0)
    retrieval_rerank_weight: float = Field(default=0.5, ge=0.0, le=1.0)
    retrieval_similarity_threshold: float = Field(default=0.0, ge=0.0, le=1.0)
    retrieval_context_token_budget: int = Field(default=3000, ge=1)
    retrieval_cache_ttl_seconds: int = Field(default=600, ge=1)
    retrieval_cross_encoder_enabled: bool = False
    retrieval_cross_encoder_model_id: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    retrieval_rate_limit_per_user_per_minute: int = Field(default=60, ge=1)

    # Workflow orchestration (Milestone 8)
    workflow_node_timeout_seconds: float = Field(default=30.0, gt=0.0)
    workflow_node_max_retries: int = Field(default=3, ge=1)
    workflow_circuit_breaker_failure_threshold: int = Field(default=5, ge=1)
    workflow_circuit_breaker_cooldown_seconds: int = Field(default=60, ge=1)
    workflow_rate_limit_per_user_per_minute: int = Field(default=20, ge=1)

    # Multi-LLM Gateway (Milestone 9)
    llm_gateway_openai_api_key: str | None = None
    llm_gateway_anthropic_api_key: str | None = None
    llm_gateway_gemini_api_key: str | None = None
    llm_gateway_azure_openai_api_key: str | None = None
    llm_gateway_azure_openai_endpoint: str | None = None
    llm_gateway_azure_openai_api_version: str = "2024-08-01-preview"
    llm_gateway_ollama_base_url: str = "http://localhost:11434"
    llm_gateway_request_timeout_seconds: float = Field(default=30.0, gt=0.0)
    llm_gateway_max_retries: int = Field(default=2, ge=0)
    llm_gateway_max_fallback_attempts: int = Field(default=3, ge=1)
    llm_gateway_circuit_breaker_failure_threshold: int = Field(default=5, ge=1)
    llm_gateway_circuit_breaker_cooldown_seconds: int = Field(default=60, ge=1)
    llm_gateway_cache_ttl_seconds: int = Field(default=300, ge=1)
    llm_gateway_routing_strategy: str = "cost"
    llm_gateway_provider_priority_order: str = "openai,anthropic,google_gemini,azure_openai,ollama"
    llm_gateway_rate_limit_per_user_per_minute: int = Field(default=15, ge=1)

    # Memory (Milestone 11)
    memory_max_short_term_turns: int = Field(default=10, ge=1)
    memory_context_cache_ttl_seconds: int = Field(default=300, ge=1)
    memory_item_ttl_days: int = Field(default=90, ge=1)

    # Answer Generation (Milestone 11/12)
    answer_generation_grounding_threshold: float = Field(default=0.1, ge=0.0, le=1.0)

    # Question Orchestration (Milestone 12)
    questions_rate_limit_per_user_per_minute: int = Field(default=15, ge=1)

    # Notifications (Milestone 12)
    notifications_webhook_timeout_seconds: float = Field(default=10.0, gt=0.0)

    # Background Workers (Milestone 13) — Celery + RabbitMQ. `celery_enabled`
    # gates whether the API composition root wires `CeleryQueueAdapter`
    # (production) or keeps the existing `BackgroundTasksQueueAdapter`
    # (local dev / this sandbox, no RabbitMQ broker available) — the same
    # feature-flag-style gating `configure_telemetry` already uses for OTel.
    celery_enabled: bool = False
    celery_broker_url: str = "amqp://guest:guest@localhost:5672//"
    celery_result_backend: str = "redis://localhost:6379/1"
    celery_task_max_retries: int = Field(default=3, ge=0)
    celery_task_retry_backoff_seconds: float = Field(default=1.0, gt=0.0)

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        valid_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        normalized = value.upper()
        if normalized not in valid_levels:
            raise ValueError(f"log_level must be one of {sorted(valid_levels)}, got {value!r}")
        return normalized

    @property
    def is_production(self) -> bool:
        return self.app_env == Environment.PRODUCTION


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide cached Settings instance.

    Cached (not re-parsed per call) since environment configuration is
    immutable for the lifetime of the process; `lru_cache` also gives us a
    single, deterministic construction point for FastAPI's dependency graph.
    """

    return Settings()
