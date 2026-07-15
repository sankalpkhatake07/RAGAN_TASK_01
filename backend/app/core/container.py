"""Composition root: constructs and holds process-wide infrastructure singletons.

Per ARCHITECTURE.md §6, outbound dependencies are wired at the composition
root and injected via ports; this container is that single construction
point. It is built once in the FastAPI `lifespan` (see `app.core.lifespan`)
and attached to `app.state.container` — request-scoped `Depends` functions
in `app.api.dependencies` (and each module's own `api/dependencies.py`)
read from it rather than constructing anything themselves.
"""

from dataclasses import dataclass

from qdrant_client import AsyncQdrantClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.config import ObjectStorageBackend, Settings
from app.domain.ports.feature_flag_port import FeatureFlagPort
from app.domain.ports.object_storage_port import ObjectStoragePort
from app.domain.ports.rate_limiter_port import RateLimiterPort
from app.domain.ports.virus_scan_port import VirusScanPort
from app.infrastructure.cache.redis_client import create_redis_client
from app.infrastructure.db.session import create_engine, create_session_factory
from app.infrastructure.queue.task_registry import TaskRegistry
from app.infrastructure.ratelimit.in_memory_rate_limiter import InMemorySlidingWindowRateLimiter
from app.infrastructure.resilience.circuit_breaker import CircuitBreaker
from app.infrastructure.security.noop_virus_scan_adapter import NoOpVirusScanAdapter
from app.infrastructure.storage.local_filesystem_adapter import LocalFileSystemStorageAdapter
from app.infrastructure.storage.s3_compatible_adapter import S3CompatibleStorageAdapter
from app.infrastructure.vectorstore.qdrant_client import create_qdrant_client
from app.modules.chunking.infrastructure.task_handlers import register_chunking_task_handlers
from app.modules.embedding.infrastructure.task_handlers import register_embedding_task_handlers
from app.modules.feature_flags.infrastructure.redis_feature_flag_adapter import (
    RedisFeatureFlagAdapter,
)
from app.modules.identity.domain.ports.notifications import EmailSenderPort
from app.modules.identity.domain.ports.security import PasswordHasherPort, TokenSignerPort
from app.modules.identity.domain.ports.session_cache import SessionRevocationCachePort
from app.modules.identity.infrastructure.email_sender import LoggingEmailSender
from app.modules.identity.infrastructure.password_hasher import Argon2idPasswordHasher
from app.modules.identity.infrastructure.session_cache import RedisSessionRevocationCache
from app.modules.identity.infrastructure.token_signer import PyJwtRs256TokenSigner
from app.modules.llm_gateway.infrastructure.health_tracker import ProviderHealthTracker
from app.modules.memory.infrastructure.task_handlers import register_memory_task_handlers
from app.modules.notifications.domain.ports.sender import EmailNotifierPort, WebhookNotifierPort
from app.modules.notifications.infrastructure.http_webhook_notifier import HttpWebhookNotifier
from app.modules.notifications.infrastructure.logging_email_notifier import LoggingEmailNotifier


@dataclass(slots=True)
class Container:
    """Process-wide infrastructure singletons, constructed once at startup."""

    settings: Settings
    db_engine: AsyncEngine
    db_session_factory: async_sessionmaker[AsyncSession]
    redis_client: Redis
    qdrant_client: AsyncQdrantClient
    rate_limiter: RateLimiterPort
    password_hasher: PasswordHasherPort
    token_signer: TokenSignerPort
    email_sender: EmailSenderPort
    session_revocation_cache: SessionRevocationCachePort
    feature_flag_port: FeatureFlagPort
    object_storage: ObjectStoragePort
    virus_scan: VirusScanPort
    task_registry: TaskRegistry
    workflow_circuit_breaker: CircuitBreaker
    """Process-wide, per-node-type breaker state (Milestone 8) — must
    outlive any single request for the breaker to mean anything; rebuilt
    fresh per request it would never actually trip."""
    llm_provider_circuit_breaker: CircuitBreaker
    """Process-wide, per-provider-name breaker state (Milestone 9) —
    a second, independent `CircuitBreaker` instance from `workflow`'s
    (separate failure domains: a Qdrant outage tripping `workflow`'s
    breaker must never affect LLM provider routing, and vice versa)."""
    llm_provider_health_tracker: ProviderHealthTracker
    """Process-wide rolling per-provider latency history (Milestone 9) —
    `ProviderRouter`'s latency-based routing strategy reads this."""
    email_notifier: EmailNotifierPort
    webhook_notifier: WebhookNotifierPort

    async def close(self) -> None:
        """Release all held resources. Called from the lifespan shutdown phase."""

        await self.db_engine.dispose()
        await self.redis_client.aclose()
        await self.qdrant_client.close()


async def build_container(settings: Settings) -> Container:
    """Construct the process-wide `Container` from validated settings."""

    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    redis_client = create_redis_client(settings)
    qdrant_client = create_qdrant_client(settings)
    rate_limiter = InMemorySlidingWindowRateLimiter(
        max_requests=settings.rate_limit_default_max_requests,
        window_seconds=settings.rate_limit_default_window_seconds,
    )
    token_signer = PyJwtRs256TokenSigner(
        private_key=settings.jwt_private_key,
        public_key=settings.jwt_public_key,
        key_id=settings.jwt_key_id,
        issuer=settings.jwt_issuer,
    )
    object_storage: ObjectStoragePort
    if settings.object_storage_backend == ObjectStorageBackend.S3:
        object_storage = S3CompatibleStorageAdapter(
            bucket=settings.object_storage_s3_bucket,
            region=settings.object_storage_s3_region,
            endpoint_url=settings.object_storage_s3_endpoint_url,
            access_key_id=settings.object_storage_s3_access_key_id,
            secret_access_key=settings.object_storage_s3_secret_access_key,
        )
    else:
        object_storage = LocalFileSystemStorageAdapter(
            root_dir=settings.object_storage_local_root,
            base_url=settings.object_storage_local_base_url,
            signing_secret=settings.object_storage_local_url_signing_secret,
        )

    task_registry = TaskRegistry()

    container = Container(
        settings=settings,
        db_engine=engine,
        db_session_factory=session_factory,
        redis_client=redis_client,
        qdrant_client=qdrant_client,
        rate_limiter=rate_limiter,
        password_hasher=Argon2idPasswordHasher(),
        token_signer=token_signer,
        email_sender=LoggingEmailSender(),
        session_revocation_cache=RedisSessionRevocationCache(redis_client),
        feature_flag_port=RedisFeatureFlagAdapter(
            redis_client,
            session_factory,
            cache_ttl_seconds=settings.feature_flag_cache_ttl_seconds,
        ),
        object_storage=object_storage,
        virus_scan=NoOpVirusScanAdapter(),
        task_registry=task_registry,
        workflow_circuit_breaker=CircuitBreaker(
            failure_threshold=settings.workflow_circuit_breaker_failure_threshold,
            cooldown_seconds=settings.workflow_circuit_breaker_cooldown_seconds,
        ),
        llm_provider_circuit_breaker=CircuitBreaker(
            failure_threshold=settings.llm_gateway_circuit_breaker_failure_threshold,
            cooldown_seconds=settings.llm_gateway_circuit_breaker_cooldown_seconds,
        ),
        llm_provider_health_tracker=ProviderHealthTracker(),
        email_notifier=LoggingEmailNotifier(),
        webhook_notifier=HttpWebhookNotifier(
            timeout_seconds=settings.notifications_webhook_timeout_seconds
        ),
    )

    # Each module with background tasks registers its own handlers here,
    # once, at composition-root startup — the same place every other
    # cross-cutting adapter is wired (ARCHITECTURE.md §6). This is also
    # exactly the seam a future Celery/RabbitMQ/Arq adapter swap touches:
    # the handler functions themselves stay identical, only how they get
    # invoked (in-process vs. a real worker picking up a queued message)
    # changes.
    register_chunking_task_handlers(container)
    register_embedding_task_handlers(container)
    register_memory_task_handlers(container)

    return container
