"""`GenerateAnswerUseCase` — the AI Intelligence Layer's integration
point. Composes, in order: the Prompt Registry (resolve + render),
Conversation Memory (context injection), the Multi-LLM Gateway
(generation), the Citation Engine (grounding), and AI Guardrails
(safety), then persists one `Answer` row and formats the response.

Deliberately **not** wired into `app.modules.workflow` — `workflow` is
frozen (Milestone 8), and its `llm_router`/`citation_assembly`/
`final_formatter` nodes were built as forward-compatible stubs precisely
so a future milestone could build the real capability without reopening
the graph. This *is* that capability; wiring the graph to call it is
Question Orchestration's job (still not-yet-implemented, per this
milestone's own "Do NOT: Student APIs" boundary) — so this use case is
published and fully tested, with no HTTP route yet to reach it.
"""

from app.application.use_case import UseCase
from app.core.logging import get_logger
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.ai_platform.application.use_cases.resolve_active_prompt_use_case import (
    ResolveActivePromptForTemplateKeyUseCase,
    ResolveActivePromptRequest,
)
from app.modules.ai_platform.domain.entities import PromptVariable
from app.modules.ai_platform.infrastructure.rendering.template_renderer import render
from app.modules.answer_generation.application.dtos import (
    CitationView,
    GenerateAnswerRequest,
    GenerateAnswerResponse,
)
from app.modules.answer_generation.domain.entities import Answer, AnswerCitation
from app.modules.answer_generation.domain.enums import AuditAction
from app.modules.answer_generation.domain.exceptions import NoActivePromptAvailableError
from app.modules.answer_generation.domain.guardrails import (
    SUBSYSTEM_FAILURE_REFUSAL_MESSAGE,
    GuardrailReport,
    run_guardrails,
    safe_refusal_text,
)
from app.modules.answer_generation.domain.response_formatter import format_json, format_markdown
from app.modules.answer_generation.infrastructure.metrics import GUARDRAIL_DECISIONS_TOTAL
from app.modules.answer_generation.infrastructure.unit_of_work import AnswerGenerationUnitOfWork
from app.modules.citation.application.dtos import BuildCitationsRequest
from app.modules.citation.application.use_cases.citation_use_cases import BuildCitationsUseCase
from app.modules.llm_gateway.application.dtos import GenerateCompletionRequest
from app.modules.llm_gateway.application.use_cases.generate_completion_use_case import (
    GenerateCompletionUseCase,
)
from app.modules.llm_gateway.domain.enums import MessageRole
from app.modules.llm_gateway.domain.value_objects import LLMMessage
from app.shared.utils.id_utils import generate_entity_id

logger = get_logger(__name__)

_SYSTEM_INSTRUCTION = (
    "You are a grounded study assistant. Answer only using the provided "
    "context. If the context does not contain the answer, say so plainly "
    "rather than guessing."
)


class GenerateAnswerUseCase(UseCase[GenerateAnswerRequest, GenerateAnswerResponse]):
    def __init__(
        self,
        uow: AnswerGenerationUnitOfWork,
        resolve_prompt_use_case: ResolveActivePromptForTemplateKeyUseCase,
        generate_completion_use_case: GenerateCompletionUseCase,
        build_citations_use_case: BuildCitationsUseCase,
        *,
        grounding_threshold: float,
    ) -> None:
        self._uow = uow
        self._resolve_prompt_use_case = resolve_prompt_use_case
        self._generate_completion_use_case = generate_completion_use_case
        self._build_citations_use_case = build_citations_use_case
        self._grounding_threshold = grounding_threshold

    async def execute(self, request: GenerateAnswerRequest) -> GenerateAnswerResponse:
        prompt_version = await self._resolve_prompt_use_case.execute(
            ResolveActivePromptRequest(template_key=request.prompt_template_key)
        )
        if prompt_version is None:
            raise NoActivePromptAvailableError(
                f"No active prompt version for template "
                f"{request.prompt_template_key!r} — register and promote one first"
            )

        context_text = "\n\n".join(block.content for block in request.retrieved_blocks)
        variables = [
            PromptVariable(
                prompt_version_id=prompt_version.id,
                name=spec.name,
                is_required=spec.is_required,
                default_value=spec.default_value,
            )
            for spec in prompt_version.variables
        ]
        rendered = render(
            prompt_version.body,
            variables,
            {
                "question": request.question_text,
                "context": context_text,
                "memory_summary": request.memory_summary,
            },
        )

        answer_id = generate_entity_id()
        completion = await self._generate_completion_use_case.execute(
            GenerateCompletionRequest(
                actor_id=request.user_id,
                tenant_id=request.tenant_id,
                messages=(
                    LLMMessage(role=MessageRole.SYSTEM, content=_SYSTEM_INSTRUCTION),
                    LLMMessage(role=MessageRole.USER, content=rendered.text),
                ),
                capability_tag=request.model_capability_tag,
                prompt_version_id=prompt_version.id,
                answer_id=answer_id,
            )
        )

        citations_response = await self._build_citations_use_case.execute(
            BuildCitationsRequest(answer_text=completion.content, blocks=request.retrieved_blocks)
        )

        # Fail closed: a bug in the (pure, dependency-free) guardrail
        # checks themselves must never be interpreted as "no violation
        # found" — an exception here blocks the response exactly like a
        # detected safety violation would, rather than letting whatever
        # `completion.content` is through unchecked.
        try:
            guardrail_report = run_guardrails(
                question_text=request.question_text,
                answer_text=completion.content,
                grounding_score=citations_response.grounding_score,
                grounding_threshold=self._grounding_threshold,
            )
        except Exception:  # noqa: BLE001
            logger.error("guardrail_subsystem_failure", answer_id=str(answer_id), exc_info=True)
            guardrail_report = GuardrailReport(
                passed=False,
                flags=["guardrail_subsystem_error"],
                safety_passed=False,
                grounding_passed=True,
            )

        answer_citations = [
            AnswerCitation(
                chunk_id=c.chunk_id,
                excerpt=c.excerpt,
                confidence=c.confidence,
                chapter=c.chapter,
                section=c.section,
                page_number=c.page_number,
                referenced=c.referenced,
            )
            for c in citations_response.citations
        ]
        confidence_score = _confidence_from_finish_reason(completion.finish_reason)

        # `guardrail_passed=False` is a terminal decision, not advisory:
        # the real generated text/citations never leave this method. Only
        # the safe refusal copy is persisted and returned — the model's
        # actual output is never written to any table the answer/history
        # APIs (or conversation memory, which reuses `answer_text` as the
        # next turn's context) can read back (RELEASE_VALIDATION_REPORT.md
        # Phase 12; RAG_DESIGN.md §8's "both must pass before release").
        if guardrail_report.passed:
            final_answer_text = completion.content
            final_markdown = format_markdown(completion.content, answer_citations)
            final_json = format_json(
                answer_text=completion.content,
                citations=answer_citations,
                confidence_score=confidence_score,
                grounding_score=citations_response.grounding_score,
            )
            final_citations = answer_citations
        else:
            refusal_text = (
                SUBSYSTEM_FAILURE_REFUSAL_MESSAGE
                if "guardrail_subsystem_error" in guardrail_report.flags
                else safe_refusal_text(guardrail_report)
            )
            final_answer_text = refusal_text
            final_markdown = refusal_text
            final_json = format_json(
                answer_text=refusal_text,
                citations=[],
                confidence_score=confidence_score,
                grounding_score=citations_response.grounding_score,
            )
            final_citations = []

        answer = Answer(
            id=answer_id,
            conversation_id=request.conversation_id,
            user_id=request.user_id,
            tenant_id=request.tenant_id,
            question_text=request.question_text,
            answer_text=final_answer_text,
            formatted_markdown=final_markdown,
            citations=final_citations,
            confidence_score=confidence_score,
            grounding_score=citations_response.grounding_score,
            guardrail_flags=guardrail_report.flags,
            guardrail_passed=guardrail_report.passed,
            model_version_id=completion.model_version_id,
            prompt_version_id=prompt_version.id,
            llm_request_log_id=completion.request_log_id,
        )
        async with self._uow:
            await self._uow.answers.add(answer)
            if not guardrail_report.passed:
                category = (
                    "subsystem_error"
                    if "guardrail_subsystem_error" in guardrail_report.flags
                    else ("safety" if not guardrail_report.safety_passed else "grounding")
                )
                # Records the decision and flag *names* only — never the
                # question/answer text (`SECURITY.md` §5c).
                await self._uow.audit_logs.add(
                    AuditLogEntry(
                        tenant_id=request.tenant_id,
                        actor_id=request.user_id,
                        action=AuditAction.GUARDRAIL_BLOCKED.value,
                        target_type="answer",
                        target_id=answer_id,
                        metadata={"category": category, "flags": ",".join(guardrail_report.flags)},
                    )
                )

        GUARDRAIL_DECISIONS_TOTAL.labels(
            decision="pass" if guardrail_report.passed else "block",
            category="none"
            if guardrail_report.passed
            else (
                "subsystem_error"
                if "guardrail_subsystem_error" in guardrail_report.flags
                else ("safety" if not guardrail_report.safety_passed else "grounding")
            ),
        ).inc()

        return GenerateAnswerResponse(
            answer_id=answer_id,
            question_text=request.question_text,
            answer_text=final_answer_text,
            formatted_markdown=final_markdown,
            formatted_json=final_json,
            citations=[
                CitationView(
                    chunk_id=c.chunk_id,
                    excerpt=c.excerpt,
                    confidence=c.confidence,
                    chapter=c.chapter,
                    section=c.section,
                    page_number=c.page_number,
                    referenced=c.referenced,
                )
                for c in final_citations
            ],
            confidence_score=answer.confidence_score,
            grounding_score=answer.grounding_score,
            guardrail_flags=answer.guardrail_flags,
            guardrail_passed=answer.guardrail_passed,
            model_version_id=answer.model_version_id,
            prompt_version_id=answer.prompt_version_id,
        )


def _confidence_from_finish_reason(finish_reason: str) -> float:
    """A real, deterministic confidence proxy: a clean `"stop"` finish is
    high confidence; a truncated (`"length"`) or otherwise abnormal
    finish lowers it — not a fabricated number, an honest signal already
    available on every completion with no extra provider call."""

    return 0.9 if finish_reason == "stop" else 0.5
