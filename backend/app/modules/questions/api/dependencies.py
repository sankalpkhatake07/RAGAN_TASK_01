"""FastAPI `Depends` providers for `questions` — the module with by far
the largest dependency graph in this codebase, since `AskDoubtUseCase`/
`GetQuestionUseCase` are the first real callers composing Retrieval,
Memory, the Prompt Registry, the Multi-LLM Gateway, the Citation Engine,
Answer Generation, and OCR all in one place. Every piece is built by
importing and reusing each owning module's own `api/dependencies.py`
provider functions directly (composing `Depends` across module
boundaries) — never by reaching into another module's internals.
"""

from typing import Annotated

from fastapi import Depends

from app.api.dependencies import get_container
from app.core.container import Container
from app.modules.ai_platform.api.dependencies import get_resolve_active_prompt_use_case
from app.modules.ai_platform.application.use_cases.resolve_active_prompt_use_case import (
    ResolveActivePromptForTemplateKeyUseCase,
)
from app.modules.answer_generation.application.use_cases.generate_answer_use_case import (
    GenerateAnswerUseCase,
)
from app.modules.answer_generation.infrastructure.unit_of_work import AnswerGenerationUnitOfWork
from app.modules.citation.application.use_cases.citation_use_cases import BuildCitationsUseCase
from app.modules.llm_gateway.api.dependencies import get_generate_completion_use_case
from app.modules.llm_gateway.application.use_cases.generate_completion_use_case import (
    GenerateCompletionUseCase,
)
from app.modules.memory.application.use_cases.memory_use_cases import (
    AppendConversationTurnUseCase,
    GetConversationContextUseCase,
)
from app.modules.memory.infrastructure.memory_cache import MemoryContextCache
from app.modules.memory.infrastructure.unit_of_work import MemoryUnitOfWork
from app.modules.notifications.api.dependencies import get_send_notification_use_case
from app.modules.notifications.application.use_cases.send_notification_use_case import (
    SendNotificationUseCase,
)
from app.modules.ocr.api.dependencies import get_submit_use_case
from app.modules.ocr.application.use_cases.get_use_case import GetOCRJobUseCase
from app.modules.ocr.application.use_cases.submit_use_case import SubmitOCRJobUseCase
from app.modules.ocr.infrastructure.unit_of_work import OCRUnitOfWork
from app.modules.questions.application.services.question_answering_service import (
    QuestionAnsweringService,
)
from app.modules.questions.application.use_cases.ask_doubt_use_case import AskDoubtUseCase
from app.modules.questions.application.use_cases.content_approval_use_cases import (
    ListFlaggedFeedbackUseCase,
)
from app.modules.questions.application.use_cases.get_question_use_case import GetQuestionUseCase
from app.modules.questions.application.use_cases.query_use_cases import (
    ListQuestionsUseCase,
    SearchQuestionsUseCase,
    SetBookmarkUseCase,
    SetFavoriteUseCase,
    SubmitFeedbackUseCase,
)
from app.modules.questions.application.use_cases.submit_from_upload_use_case import (
    SubmitQuestionFromUploadUseCase,
)
from app.modules.questions.infrastructure.unit_of_work import QuestionsUnitOfWork
from app.modules.retrieval.api.dependencies import get_retrieve_context_use_case
from app.modules.retrieval.application.use_cases.retrieve_context_use_case import (
    RetrieveContextUseCase,
)

ContainerDep = Annotated[Container, Depends(get_container)]


def get_questions_uow(container: ContainerDep) -> QuestionsUnitOfWork:
    return QuestionsUnitOfWork(container.db_session_factory)


QuestionsUowDep = Annotated[QuestionsUnitOfWork, Depends(get_questions_uow)]


def get_memory_context_cache(container: ContainerDep) -> MemoryContextCache:
    return MemoryContextCache(
        container.redis_client, ttl_seconds=container.settings.memory_context_cache_ttl_seconds
    )


MemoryContextCacheDep = Annotated[MemoryContextCache, Depends(get_memory_context_cache)]


def get_append_turn_use_case(
    container: ContainerDep, cache: MemoryContextCacheDep
) -> AppendConversationTurnUseCase:
    return AppendConversationTurnUseCase(
        MemoryUnitOfWork(container.db_session_factory),
        cache,
        max_short_term_turns=container.settings.memory_max_short_term_turns,
        item_ttl_days=container.settings.memory_item_ttl_days,
    )


def get_memory_context_use_case(
    container: ContainerDep, cache: MemoryContextCacheDep
) -> GetConversationContextUseCase:
    return GetConversationContextUseCase(MemoryUnitOfWork(container.db_session_factory), cache)


def get_answer_generation_uow(container: ContainerDep) -> AnswerGenerationUnitOfWork:
    return AnswerGenerationUnitOfWork(container.db_session_factory)


AnswerGenerationUowDep = Annotated[AnswerGenerationUnitOfWork, Depends(get_answer_generation_uow)]


def get_generate_answer_use_case(
    container: ContainerDep,
    uow: AnswerGenerationUowDep,
    resolve_prompt_use_case: Annotated[
        ResolveActivePromptForTemplateKeyUseCase, Depends(get_resolve_active_prompt_use_case)
    ],
    generate_completion_use_case: Annotated[
        GenerateCompletionUseCase, Depends(get_generate_completion_use_case)
    ],
) -> GenerateAnswerUseCase:
    return GenerateAnswerUseCase(
        uow,
        resolve_prompt_use_case,
        generate_completion_use_case,
        BuildCitationsUseCase(),
        grounding_threshold=container.settings.answer_generation_grounding_threshold,
    )


def get_answering_service(
    retrieve_context_use_case: Annotated[
        RetrieveContextUseCase, Depends(get_retrieve_context_use_case)
    ],
    get_memory_context_use_case_: Annotated[
        GetConversationContextUseCase, Depends(get_memory_context_use_case)
    ],
    append_turn_use_case: Annotated[
        AppendConversationTurnUseCase, Depends(get_append_turn_use_case)
    ],
    generate_answer_use_case: Annotated[
        GenerateAnswerUseCase, Depends(get_generate_answer_use_case)
    ],
) -> QuestionAnsweringService:
    return QuestionAnsweringService(
        retrieve_context_use_case,
        get_memory_context_use_case_,
        append_turn_use_case,
        generate_answer_use_case,
    )


AnsweringServiceDep = Annotated[QuestionAnsweringService, Depends(get_answering_service)]


def get_ask_doubt_use_case(
    uow: QuestionsUowDep,
    answering_service: AnsweringServiceDep,
    send_notification_use_case: Annotated[
        SendNotificationUseCase, Depends(get_send_notification_use_case)
    ],
) -> AskDoubtUseCase:
    return AskDoubtUseCase(uow, answering_service, send_notification_use_case)


def get_submit_question_from_upload_use_case(
    uow: QuestionsUowDep,
    submit_ocr_job_use_case: Annotated[SubmitOCRJobUseCase, Depends(get_submit_use_case)],
) -> SubmitQuestionFromUploadUseCase:
    return SubmitQuestionFromUploadUseCase(uow, submit_ocr_job_use_case)


def get_ocr_job_use_case(container: ContainerDep) -> GetOCRJobUseCase:
    return GetOCRJobUseCase(OCRUnitOfWork(container.db_session_factory))


def get_get_question_use_case(
    uow: QuestionsUowDep,
    answer_generation_uow: AnswerGenerationUowDep,
    get_ocr_job_use_case_: Annotated[GetOCRJobUseCase, Depends(get_ocr_job_use_case)],
    answering_service: AnsweringServiceDep,
) -> GetQuestionUseCase:
    return GetQuestionUseCase(uow, answer_generation_uow, get_ocr_job_use_case_, answering_service)


def get_list_questions_use_case(uow: QuestionsUowDep) -> ListQuestionsUseCase:
    return ListQuestionsUseCase(uow)


def get_search_questions_use_case(uow: QuestionsUowDep) -> SearchQuestionsUseCase:
    return SearchQuestionsUseCase(uow)


def get_set_bookmark_use_case(uow: QuestionsUowDep) -> SetBookmarkUseCase:
    return SetBookmarkUseCase(uow)


def get_set_favorite_use_case(uow: QuestionsUowDep) -> SetFavoriteUseCase:
    return SetFavoriteUseCase(uow)


def get_submit_feedback_use_case(uow: QuestionsUowDep) -> SubmitFeedbackUseCase:
    return SubmitFeedbackUseCase(uow)


def get_list_flagged_feedback_use_case(uow: QuestionsUowDep) -> ListFlaggedFeedbackUseCase:
    return ListFlaggedFeedbackUseCase(uow)
