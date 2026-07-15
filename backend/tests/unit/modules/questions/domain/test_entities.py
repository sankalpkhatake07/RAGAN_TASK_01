from uuid import uuid4

import pytest

from app.modules.questions.domain.entities import Question
from app.modules.questions.domain.enums import QuestionSource, QuestionStatus
from app.modules.questions.domain.exceptions import IllegalQuestionStateError


def _question(status: QuestionStatus = QuestionStatus.PENDING) -> Question:
    return Question(
        user_id=uuid4(), conversation_id=uuid4(), source=QuestionSource.TEXT, status=status
    )


def test_mark_answered_from_pending_succeeds() -> None:
    question = _question()
    answer_id = uuid4()
    question.mark_answered(question_text="What is X?", answer_id=answer_id)
    assert question.status is QuestionStatus.ANSWERED
    assert question.answer_id == answer_id


def test_mark_answered_from_answered_raises() -> None:
    question = _question(status=QuestionStatus.ANSWERED)
    with pytest.raises(IllegalQuestionStateError):
        question.mark_answered(question_text="x", answer_id=uuid4())


def test_mark_failed_from_processing_ocr_succeeds() -> None:
    question = _question(status=QuestionStatus.PROCESSING_OCR)
    question.mark_failed()
    assert question.status is QuestionStatus.FAILED


def test_mark_failed_from_answered_raises() -> None:
    question = _question(status=QuestionStatus.ANSWERED)
    with pytest.raises(IllegalQuestionStateError):
        question.mark_failed()


def test_set_bookmarked_and_favorited_toggle() -> None:
    question = _question()
    question.set_bookmarked(True)
    question.set_favorited(True)
    assert question.is_bookmarked is True
    assert question.is_favorited is True
    question.set_bookmarked(False)
    assert question.is_bookmarked is False
