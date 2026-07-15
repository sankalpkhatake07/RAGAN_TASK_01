"""Question Orchestration API — Ask Doubt, Upload Image, Upload PDF,
Conversation History, Bookmarks, Favorites, Feedback, Question Search
(`API_SPEC.md` §4, Milestone 12).
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status

from app.api.schemas.envelope import ResponseEnvelope, ResponseMeta
from app.core.container import Container
from app.domain.exceptions import RateLimitedError
from app.domain.value_objects import CorrelationId
from app.modules.identity.api.dependencies import CurrentPrincipalDep, require_permission
from app.modules.identity.domain.ports.security import AccessTokenClaims
from app.modules.identity.domain.services.permissions import Permission
from app.modules.questions.api.dependencies import (
    get_ask_doubt_use_case,
    get_get_question_use_case,
    get_list_flagged_feedback_use_case,
    get_list_questions_use_case,
    get_search_questions_use_case,
    get_set_bookmark_use_case,
    get_set_favorite_use_case,
    get_submit_feedback_use_case,
    get_submit_question_from_upload_use_case,
)
from app.modules.questions.api.schemas import (
    AnsweredQuestionResponseSchema,
    AskDoubtRequestSchema,
    CitationResponseSchema,
    FeedbackResponseSchema,
    QuestionResponseSchema,
    SetBookmarkRequestSchema,
    SetFavoriteRequestSchema,
    SubmitFeedbackRequestSchema,
)
from app.modules.questions.application.dtos import (
    AnsweredQuestionDetail,
    AskDoubtRequest,
    FeedbackSummary,
    GetQuestionRequest,
    ListQuestionsRequest,
    QuestionSummary,
    SearchQuestionsRequest,
    SetBookmarkRequest,
    SetFavoriteRequest,
    SubmitFeedbackRequest,
    SubmitQuestionFromUploadRequest,
)
from app.modules.questions.application.use_cases.ask_doubt_use_case import AskDoubtUseCase
from app.modules.questions.application.use_cases.content_approval_use_cases import (
    ListFlaggedFeedbackRequest,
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
from app.modules.questions.domain.enums import FeedbackSentiment, QuestionSource

router = APIRouter(prefix="/questions", tags=["questions"])
admin_router = APIRouter(prefix="/admin/content-approval", tags=["content-approval-admin"])


def _meta() -> ResponseMeta:
    correlation_id = CorrelationId.new()
    return ResponseMeta(correlation_id=str(correlation_id), request_id=str(correlation_id))


def _to_question_schema(summary: QuestionSummary) -> QuestionResponseSchema:
    return QuestionResponseSchema(
        id=summary.id,
        conversation_id=summary.conversation_id,
        source=summary.source.value,
        status=summary.status.value,
        question_text=summary.question_text,
        answer_id=summary.answer_id,
        source_ocr_job_id=summary.source_ocr_job_id,
        is_bookmarked=summary.is_bookmarked,
        is_favorited=summary.is_favorited,
        created_at=summary.created_at,
    )


def _to_detail_schema(detail: AnsweredQuestionDetail) -> AnsweredQuestionResponseSchema:
    return AnsweredQuestionResponseSchema(
        question=_to_question_schema(detail.question),
        answer_text=detail.answer_text,
        formatted_markdown=detail.formatted_markdown,
        citations=[CitationResponseSchema(**c) for c in detail.citations],
        confidence_score=detail.confidence_score,
        grounding_score=detail.grounding_score,
        guardrail_passed=detail.guardrail_passed,
    )


def _to_feedback_schema(summary: FeedbackSummary) -> FeedbackResponseSchema:
    return FeedbackResponseSchema(
        id=summary.id,
        question_id=summary.question_id,
        sentiment=summary.sentiment.value,
        comment=summary.comment,
        created_at=summary.created_at,
    )


async def _enforce_questions_rate_limit(request: Request, principal: CurrentPrincipalDep) -> None:
    container: Container = request.app.state.container
    result = await container.rate_limiter.check(
        f"questions-ask:{principal.user_id}",
        max_requests=container.settings.questions_rate_limit_per_user_per_minute,
        window_seconds=60,
    )
    if not result.allowed:
        raise RateLimitedError(
            "Question submission rate limit exceeded",
            retry_after_seconds=result.reset_after_seconds,
        )


@router.post(
    "/ask",
    response_model=ResponseEnvelope[AnsweredQuestionResponseSchema],
    dependencies=[Depends(_enforce_questions_rate_limit)],
)
async def ask_doubt(
    body: AskDoubtRequestSchema,
    principal: CurrentPrincipalDep,
    use_case: Annotated[AskDoubtUseCase, Depends(get_ask_doubt_use_case)],
) -> ResponseEnvelope[AnsweredQuestionResponseSchema]:
    result = await use_case.execute(
        AskDoubtRequest(
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            conversation_id=body.conversation_id,
            question_text=body.question_text,
            notify_webhook_url=body.notify_webhook_url,
        )
    )
    return ResponseEnvelope(data=_to_detail_schema(result), meta=_meta())


async def _submit_upload(
    source: QuestionSource,
    conversation_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: SubmitQuestionFromUploadUseCase,
    file: UploadFile,
) -> ResponseEnvelope[QuestionResponseSchema]:
    file_content = await file.read()
    result = await use_case.execute(
        SubmitQuestionFromUploadRequest(
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            conversation_id=conversation_id,
            source=source,
            file_content=file_content,
            file_name=file.filename or "upload",
            declared_content_type=file.content_type or "application/octet-stream",
        )
    )
    return ResponseEnvelope(data=_to_question_schema(result), meta=_meta())


@router.post(
    "/upload/image",
    response_model=ResponseEnvelope[QuestionResponseSchema],
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(_enforce_questions_rate_limit)],
)
async def upload_image(
    principal: CurrentPrincipalDep,
    use_case: Annotated[
        SubmitQuestionFromUploadUseCase, Depends(get_submit_question_from_upload_use_case)
    ],
    conversation_id: Annotated[UUID, Query()],
    file: Annotated[UploadFile, File()],
) -> ResponseEnvelope[QuestionResponseSchema]:
    return await _submit_upload(QuestionSource.IMAGE, conversation_id, principal, use_case, file)


@router.post(
    "/upload/pdf",
    response_model=ResponseEnvelope[QuestionResponseSchema],
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(_enforce_questions_rate_limit)],
)
async def upload_pdf(
    principal: CurrentPrincipalDep,
    use_case: Annotated[
        SubmitQuestionFromUploadUseCase, Depends(get_submit_question_from_upload_use_case)
    ],
    conversation_id: Annotated[UUID, Query()],
    file: Annotated[UploadFile, File()],
) -> ResponseEnvelope[QuestionResponseSchema]:
    return await _submit_upload(QuestionSource.PDF, conversation_id, principal, use_case, file)


@router.get("", response_model=ResponseEnvelope[list[QuestionResponseSchema]])
async def list_questions(
    principal: CurrentPrincipalDep,
    use_case: Annotated[ListQuestionsUseCase, Depends(get_list_questions_use_case)],
    bookmarked_only: bool = False,
    favorited_only: bool = False,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> ResponseEnvelope[list[QuestionResponseSchema]]:
    results = await use_case.execute(
        ListQuestionsRequest(
            actor_id=principal.user_id,
            bookmarked_only=bookmarked_only,
            favorited_only=favorited_only,
            limit=limit,
            offset=offset,
        )
    )
    return ResponseEnvelope(data=[_to_question_schema(r) for r in results], meta=_meta())


@router.get("/search", response_model=ResponseEnvelope[list[QuestionResponseSchema]])
async def search_questions(
    principal: CurrentPrincipalDep,
    use_case: Annotated[SearchQuestionsUseCase, Depends(get_search_questions_use_case)],
    q: str = Query(min_length=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> ResponseEnvelope[list[QuestionResponseSchema]]:
    results = await use_case.execute(
        SearchQuestionsRequest(actor_id=principal.user_id, query_text=q, limit=limit)
    )
    return ResponseEnvelope(data=[_to_question_schema(r) for r in results], meta=_meta())


@router.get("/{question_id}", response_model=ResponseEnvelope[AnsweredQuestionResponseSchema])
async def get_question(
    question_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: Annotated[GetQuestionUseCase, Depends(get_get_question_use_case)],
) -> ResponseEnvelope[AnsweredQuestionResponseSchema]:
    result = await use_case.execute(
        GetQuestionRequest(question_id=question_id, actor_id=principal.user_id)
    )
    return ResponseEnvelope(data=_to_detail_schema(result), meta=_meta())


@router.put("/{question_id}/bookmark", response_model=ResponseEnvelope[QuestionResponseSchema])
async def set_bookmark(
    question_id: UUID,
    body: SetBookmarkRequestSchema,
    principal: CurrentPrincipalDep,
    use_case: Annotated[SetBookmarkUseCase, Depends(get_set_bookmark_use_case)],
) -> ResponseEnvelope[QuestionResponseSchema]:
    result = await use_case.execute(
        SetBookmarkRequest(
            question_id=question_id, actor_id=principal.user_id, bookmarked=body.bookmarked
        )
    )
    return ResponseEnvelope(data=_to_question_schema(result), meta=_meta())


@router.put("/{question_id}/favorite", response_model=ResponseEnvelope[QuestionResponseSchema])
async def set_favorite(
    question_id: UUID,
    body: SetFavoriteRequestSchema,
    principal: CurrentPrincipalDep,
    use_case: Annotated[SetFavoriteUseCase, Depends(get_set_favorite_use_case)],
) -> ResponseEnvelope[QuestionResponseSchema]:
    result = await use_case.execute(
        SetFavoriteRequest(
            question_id=question_id, actor_id=principal.user_id, favorited=body.favorited
        )
    )
    return ResponseEnvelope(data=_to_question_schema(result), meta=_meta())


@router.post(
    "/{question_id}/feedback",
    response_model=ResponseEnvelope[FeedbackResponseSchema],
    status_code=status.HTTP_201_CREATED,
)
async def submit_feedback(
    question_id: UUID,
    body: SubmitFeedbackRequestSchema,
    principal: CurrentPrincipalDep,
    use_case: Annotated[SubmitFeedbackUseCase, Depends(get_submit_feedback_use_case)],
) -> ResponseEnvelope[FeedbackResponseSchema]:
    result = await use_case.execute(
        SubmitFeedbackRequest(
            question_id=question_id,
            actor_id=principal.user_id,
            sentiment=FeedbackSentiment(body.sentiment),
            comment=body.comment,
        )
    )
    return ResponseEnvelope(data=_to_feedback_schema(result), meta=_meta())


_ApproverPrincipalDep = Annotated[
    AccessTokenClaims, Depends(require_permission(Permission.QUESTIONS_VIEW_ANY))
]


@admin_router.get(
    "/flagged-feedback", response_model=ResponseEnvelope[list[FeedbackResponseSchema]]
)
async def list_flagged_feedback(
    principal: _ApproverPrincipalDep,
    use_case: Annotated[ListFlaggedFeedbackUseCase, Depends(get_list_flagged_feedback_use_case)],
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> ResponseEnvelope[list[FeedbackResponseSchema]]:
    results = await use_case.execute(ListFlaggedFeedbackRequest(limit=limit, offset=offset))
    return ResponseEnvelope(data=[_to_feedback_schema(r) for r in results], meta=_meta())
