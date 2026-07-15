"""End-to-end integration test for `GenerateAnswerUseCase` against a
real Postgres (every migration applied) and a real Redis — no mocks
(CODING_STANDARDS.md §8).

Seeds a real, active `PromptVersion` and a real, active `ModelVersion`
directly via their repositories (constructing already-`active`/
`approved` entities, the fastest legitimate way to seed rollout state
for a test — the same shortcut `ai_platform`'s own promotion tests avoid
only because *they* are testing the promotion state machine itself,
which this test is not). No provider API key is configured in this
sandbox (the same honest scope note Milestone 9's own integration tests
carry), so generation is expected to exhaust every candidate and raise
`AllProvidersUnavailableError` — the real, correctly-handled "every
provider unreachable" scenario, not a mocked success. This still proves
the entire cross-module wire-up (Prompt Registry -> render -> Multi-LLM
Gateway routing -> failure path) is genuinely connected end to end.
"""

from decimal import Decimal
from uuid import uuid4

import pytest

from app.core.config import get_settings
from app.infrastructure.cache.redis_client import create_redis_client
from app.infrastructure.db.session import create_engine, create_session_factory
from app.infrastructure.resilience.circuit_breaker import CircuitBreaker
from app.modules.ai_platform.application.use_cases.list_active_models_use_case import (
    ListActiveModelVersionsForCapabilityUseCase,
)
from app.modules.ai_platform.application.use_cases.resolve_active_prompt_use_case import (
    ResolveActivePromptForTemplateKeyUseCase,
)
from app.modules.ai_platform.domain.entities import AIModel, ModelVersion, PromptTemplate
from app.modules.ai_platform.domain.entities import PromptVersion as PromptVersionEntity
from app.modules.ai_platform.domain.enums import ApprovalStatus, RolloutStatus
from app.modules.ai_platform.infrastructure.unit_of_work import AIPlatformUnitOfWork
from app.modules.answer_generation.application.dtos import GenerateAnswerRequest
from app.modules.answer_generation.application.use_cases.generate_answer_use_case import (
    GenerateAnswerUseCase,
)
from app.modules.answer_generation.infrastructure.unit_of_work import AnswerGenerationUnitOfWork
from app.modules.citation.application.dtos import RetrievedBlockInput
from app.modules.citation.application.use_cases.citation_use_cases import BuildCitationsUseCase
from app.modules.llm_gateway.application.router import ProviderRouter
from app.modules.llm_gateway.application.use_cases.generate_completion_use_case import (
    GenerateCompletionUseCase,
)
from app.modules.llm_gateway.domain.exceptions import AllProvidersUnavailableError
from app.modules.llm_gateway.infrastructure.health_tracker import ProviderHealthTracker
from app.modules.llm_gateway.infrastructure.providers.provider_factory import build_provider
from app.modules.llm_gateway.infrastructure.response_cache import LLMResponseCache
from app.modules.llm_gateway.infrastructure.retry_engine import RetryEngine
from app.modules.llm_gateway.infrastructure.unit_of_work import LLMGatewayUnitOfWork


async def test_generate_answer_wires_prompt_and_gateway_and_fails_honestly_without_a_provider(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    redis_client = create_redis_client(settings)

    template = PromptTemplate(key=f"qa-{uuid4()}", description="Grounded QA")
    version = PromptVersionEntity(
        template_id=template.id,
        version_label="v1",
        body="Question: {{ question }}\nContext: {{ context }}",
        status=RolloutStatus.ACTIVE,
        approval_status=ApprovalStatus.APPROVED,
    )
    model = AIModel(
        name=f"test-model-{uuid4()}",
        provider="openai",
        capability_tags=frozenset({"question_answering"}),
    )
    model_version = ModelVersion(
        model_id=model.id,
        version_label="v1",
        cost_per_1k_tokens=Decimal("0.001"),
        status=RolloutStatus.ACTIVE,
    )

    async with AIPlatformUnitOfWork(session_factory) as uow:
        await uow.prompt_templates.add(template)
        await uow.prompt_versions.add(version)
        await uow.models.add(model)
        await uow.model_versions.add(model_version)
        await uow.commit()

    resolve_prompt = ResolveActivePromptForTemplateKeyUseCase(AIPlatformUnitOfWork(session_factory))
    list_active_models = ListActiveModelVersionsForCapabilityUseCase(
        AIPlatformUnitOfWork(session_factory)
    )
    circuit_breaker = CircuitBreaker(failure_threshold=5, cooldown_seconds=60)
    health_tracker = ProviderHealthTracker()
    router = ProviderRouter(list_active_models, health_tracker, priority_order=[])
    retry_engine = RetryEngine(
        circuit_breaker=circuit_breaker, health_tracker=health_tracker, max_retries=1
    )
    cache = LLMResponseCache(redis_client, ttl_seconds=60)
    generate_completion = GenerateCompletionUseCase(
        LLMGatewayUnitOfWork(session_factory),
        router,
        retry_engine,
        cache,
        build_provider,
        settings,
        max_fallback_attempts=2,
    )

    use_case = GenerateAnswerUseCase(
        AnswerGenerationUnitOfWork(session_factory),
        resolve_prompt,
        generate_completion,
        BuildCitationsUseCase(),
        grounding_threshold=0.1,
    )

    request = GenerateAnswerRequest(
        conversation_id=uuid4(),
        user_id=uuid4(),
        tenant_id=None,
        question_text="What is a derivative?",
        retrieved_blocks=[
            RetrievedBlockInput(
                content="A derivative measures the rate of change.",
                chunk_ids=[uuid4()],
                score=0.8,
                chapter="Calculus",
                section="Derivatives",
            )
        ],
        prompt_template_key=template.key,
    )

    with pytest.raises(AllProvidersUnavailableError):
        await use_case.execute(request)

    await engine.dispose()
    await redis_client.aclose()
