from app.modules.answer_generation.application.dtos import GenerateAnswerResponse
from app.modules.questions.application.dtos import (
    AnsweredQuestionDetail,
    FeedbackSummary,
    QuestionSummary,
)
from app.modules.questions.domain.entities import Question, QuestionFeedback


def to_question_summary(question: Question) -> QuestionSummary:
    return QuestionSummary(
        id=question.id,
        conversation_id=question.conversation_id,
        source=question.source,
        status=question.status,
        question_text=question.question_text,
        answer_id=question.answer_id,
        source_ocr_job_id=question.source_ocr_job_id,
        is_bookmarked=question.is_bookmarked,
        is_favorited=question.is_favorited,
        created_at=question.created_at,
    )


def to_answered_detail(
    summary: QuestionSummary, answer: GenerateAnswerResponse
) -> AnsweredQuestionDetail:
    return AnsweredQuestionDetail(
        question=summary,
        answer_text=answer.answer_text,
        formatted_markdown=answer.formatted_markdown,
        citations=[
            {
                "chunk_id": str(c.chunk_id),
                "excerpt": c.excerpt,
                "confidence": c.confidence,
                "chapter": c.chapter,
                "section": c.section,
                "page_number": c.page_number,
                "referenced": c.referenced,
            }
            for c in answer.citations
        ],
        confidence_score=answer.confidence_score,
        grounding_score=answer.grounding_score,
        guardrail_passed=answer.guardrail_passed,
    )


def to_feedback_summary(feedback: QuestionFeedback) -> FeedbackSummary:
    return FeedbackSummary(
        id=feedback.id,
        question_id=feedback.question_id,
        sentiment=feedback.sentiment,
        comment=feedback.comment,
        created_at=feedback.created_at,
    )
