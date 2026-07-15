from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select

from app.infrastructure.db.repository import BaseSQLAlchemyRepository
from app.modules.questions.domain.entities import Question, QuestionFeedback
from app.modules.questions.domain.enums import FeedbackSentiment, QuestionSource, QuestionStatus
from app.modules.questions.domain.ports.repositories import (
    QuestionFeedbackRepositoryPort,
    QuestionRepositoryPort,
)
from app.modules.questions.infrastructure.models import QuestionFeedbackModel, QuestionModel


class QuestionRepository(BaseSQLAlchemyRepository[Question, QuestionModel], QuestionRepositoryPort):
    model_type = QuestionModel

    def _to_entity(self, model: QuestionModel) -> Question:
        return Question(
            id=model.id,
            user_id=model.user_id,
            tenant_id=model.tenant_id,
            conversation_id=model.conversation_id,
            source=QuestionSource(model.source),
            status=QuestionStatus(model.status),
            question_text=model.question_text,
            source_ocr_job_id=model.source_ocr_job_id,
            answer_id=model.answer_id,
            is_bookmarked=model.is_bookmarked,
            is_favorited=model.is_favorited,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: Question) -> QuestionModel:
        return QuestionModel(
            id=entity.id,
            user_id=entity.user_id,
            tenant_id=entity.tenant_id,
            conversation_id=entity.conversation_id,
            source=entity.source.value,
            status=entity.status.value,
            question_text=entity.question_text,
            source_ocr_job_id=entity.source_ocr_job_id,
            answer_id=entity.answer_id,
            is_bookmarked=entity.is_bookmarked,
            is_favorited=entity.is_favorited,
        )

    async def save(self, entity: Question) -> None:
        model = await self._session.get(QuestionModel, entity.id)
        if model is None:
            return
        model.status = entity.status.value
        model.question_text = entity.question_text
        model.answer_id = entity.answer_id
        model.source_ocr_job_id = entity.source_ocr_job_id
        model.is_bookmarked = entity.is_bookmarked
        model.is_favorited = entity.is_favorited
        await self._session.flush()

    async def get_by_id_for_user(self, question_id: UUID, *, user_id: UUID) -> Question | None:
        result = await self._session.execute(
            select(QuestionModel).where(
                QuestionModel.id == question_id, QuestionModel.user_id == user_id
            )
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def list_for_user(
        self,
        user_id: UUID,
        *,
        bookmarked_only: bool = False,
        favorited_only: bool = False,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Question]:
        query = select(QuestionModel).where(QuestionModel.user_id == user_id)
        if bookmarked_only:
            query = query.where(QuestionModel.is_bookmarked.is_(True))
        if favorited_only:
            query = query.where(QuestionModel.is_favorited.is_(True))
        query = query.order_by(QuestionModel.created_at.desc()).limit(limit).offset(offset)
        result = await self._session.execute(query)
        return [self._to_entity(model) for model in result.scalars().all()]

    async def search_for_user(
        self, user_id: UUID, *, query_text: str, limit: int = 20
    ) -> list[Question]:
        result = await self._session.execute(
            select(QuestionModel)
            .where(QuestionModel.user_id == user_id)
            .where(QuestionModel.question_text.ilike(f"%{query_text}%"))
            .order_by(QuestionModel.created_at.desc())
            .limit(limit)
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def count_since(self, *, since: datetime) -> int:
        result = await self._session.execute(
            select(func.count()).select_from(QuestionModel).where(QuestionModel.created_at >= since)
        )
        return int(result.scalar_one())


class QuestionFeedbackRepository(
    BaseSQLAlchemyRepository[QuestionFeedback, QuestionFeedbackModel],
    QuestionFeedbackRepositoryPort,
):
    model_type = QuestionFeedbackModel

    def _to_entity(self, model: QuestionFeedbackModel) -> QuestionFeedback:
        return QuestionFeedback(
            id=model.id,
            question_id=model.question_id,
            user_id=model.user_id,
            sentiment=FeedbackSentiment(model.sentiment),
            comment=model.comment,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: QuestionFeedback) -> QuestionFeedbackModel:
        return QuestionFeedbackModel(
            id=entity.id,
            question_id=entity.question_id,
            user_id=entity.user_id,
            sentiment=entity.sentiment.value,
            comment=entity.comment,
        )

    async def list_for_question(self, question_id: UUID) -> list[QuestionFeedback]:
        result = await self._session.execute(
            select(QuestionFeedbackModel).where(QuestionFeedbackModel.question_id == question_id)
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def count_by_sentiment_since(self, *, since: datetime) -> dict[str, int]:
        result = await self._session.execute(
            select(QuestionFeedbackModel.sentiment, func.count())
            .where(QuestionFeedbackModel.created_at >= since)
            .group_by(QuestionFeedbackModel.sentiment)
        )
        return {sentiment: count for sentiment, count in result.all()}

    async def list_by_sentiment(
        self, sentiment: str, *, limit: int = 20, offset: int = 0
    ) -> list[QuestionFeedback]:
        result = await self._session.execute(
            select(QuestionFeedbackModel)
            .where(QuestionFeedbackModel.sentiment == sentiment)
            .order_by(QuestionFeedbackModel.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return [self._to_entity(model) for model in result.scalars().all()]
