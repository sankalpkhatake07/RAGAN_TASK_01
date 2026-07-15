"""In-memory fakes for Answer Generation use-case unit tests. Fakes the
three collaborating use cases (resolve prompt, generate completion,
build citations) rather than their whole modules' unit-of-work stacks —
`GenerateAnswerUseCase` depends on those use cases directly, not on
their infrastructure.
"""

from datetime import UTC, datetime
from decimal import Decimal
from types import TracebackType
from uuid import UUID, uuid4

from app.domain.audit_log_entry import AuditLogEntry
from app.modules.ai_platform.application.dtos import PromptVersionSummary, VariableSpec
from app.modules.ai_platform.application.use_cases.resolve_active_prompt_use_case import (
    ResolveActivePromptRequest,
)
from app.modules.ai_platform.domain.enums import ApprovalStatus, RolloutStatus
from app.modules.answer_generation.domain.entities import Answer
from app.modules.llm_gateway.application.dtos import CompletionResult, GenerateCompletionRequest


class FakeAnswerRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, Answer] = {}

    async def get_by_id(self, entity_id: UUID) -> Answer | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: Answer) -> Answer:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def list_for_conversation(self, conversation_id: UUID) -> list[Answer]:
        return [a for a in self.by_id.values() if a.conversation_id == conversation_id]


class FakeAuditLogRepository:
    def __init__(self) -> None:
        self.entries: list[AuditLogEntry] = []

    async def get_by_id(self, entity_id: UUID) -> AuditLogEntry | None:
        return next((e for e in self.entries if e.id == entity_id), None)

    async def add(self, entity: AuditLogEntry) -> AuditLogEntry:
        self.entries.append(entity)
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.entries = [e for e in self.entries if e.id != entity_id]


class FakeAnswerGenerationUnitOfWork:
    def __init__(self) -> None:
        self.answers = FakeAnswerRepository()
        self.audit_logs = FakeAuditLogRepository()

    async def __aenter__(self) -> "FakeAnswerGenerationUnitOfWork":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    async def commit(self) -> None:
        pass

    async def rollback(self) -> None:
        pass


def make_prompt_version_summary(
    *, body: str = "Q: {{ question }}\nC: {{ context }}"
) -> PromptVersionSummary:
    return PromptVersionSummary(
        id=uuid4(),
        template_id=uuid4(),
        version_label="v1",
        body=body,
        variables=(VariableSpec(name="question"), VariableSpec(name="context")),
        status=RolloutStatus.ACTIVE,
        promoted_at=None,
        approval_status=ApprovalStatus.APPROVED,
        approved_by=None,
        approved_at=None,
        created_at=datetime.now(UTC),
    )


class FakeResolveActivePromptUseCase:
    def __init__(self, summary: PromptVersionSummary | None) -> None:
        self._summary = summary
        self.calls: list[ResolveActivePromptRequest] = []

    async def execute(self, request: ResolveActivePromptRequest) -> PromptVersionSummary | None:
        self.calls.append(request)
        return self._summary


class FakeGenerateCompletionUseCase:
    def __init__(self, content: str = "A derivative measures rate of change.") -> None:
        self._content = content
        self.calls: list[GenerateCompletionRequest] = []

    async def execute(self, request: GenerateCompletionRequest) -> CompletionResult:
        self.calls.append(request)
        return CompletionResult(
            request_log_id=uuid4(),
            provider="openai",
            model="gpt-test",
            model_version_id=uuid4(),
            content=self._content,
            finish_reason="stop",
            prompt_tokens=10,
            completion_tokens=10,
            total_tokens=20,
            cost_usd=Decimal("0.001"),
            latency_ms=100,
            cache_hit=False,
            fallback_count=0,
        )
