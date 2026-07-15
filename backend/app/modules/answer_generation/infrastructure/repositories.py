"""SQLAlchemy repository implementing `AnswerRepositoryPort`."""

from uuid import UUID

from sqlalchemy import select

from app.infrastructure.db.repository import BaseSQLAlchemyRepository
from app.modules.answer_generation.domain.entities import Answer, AnswerCitation
from app.modules.answer_generation.domain.ports.repositories import AnswerRepositoryPort
from app.modules.answer_generation.infrastructure.models import AnswerModel


class AnswerRepository(BaseSQLAlchemyRepository[Answer, AnswerModel], AnswerRepositoryPort):
    model_type = AnswerModel

    def _to_entity(self, model: AnswerModel) -> Answer:
        return Answer(
            id=model.id,
            conversation_id=model.conversation_id,
            user_id=model.user_id,
            tenant_id=model.tenant_id,
            question_text=model.question_text,
            answer_text=model.answer_text,
            formatted_markdown=model.formatted_markdown,
            citations=[
                AnswerCitation(
                    chunk_id=UUID(str(c["chunk_id"])),
                    excerpt=str(c["excerpt"]),
                    confidence=float(c["confidence"]),
                    chapter=c["chapter"],
                    section=c["section"],
                    page_number=c["page_number"],
                    referenced=bool(c["referenced"]),
                )
                for c in model.citations
            ],
            confidence_score=model.confidence_score,
            grounding_score=model.grounding_score,
            guardrail_flags=list(model.guardrail_flags),
            guardrail_passed=model.guardrail_passed,
            model_version_id=model.model_version_id,
            prompt_version_id=model.prompt_version_id,
            llm_request_log_id=model.llm_request_log_id,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: Answer) -> AnswerModel:
        return AnswerModel(
            id=entity.id,
            conversation_id=entity.conversation_id,
            user_id=entity.user_id,
            tenant_id=entity.tenant_id,
            question_text=entity.question_text,
            answer_text=entity.answer_text,
            formatted_markdown=entity.formatted_markdown,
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
                for c in entity.citations
            ],
            confidence_score=entity.confidence_score,
            grounding_score=entity.grounding_score,
            guardrail_flags=list(entity.guardrail_flags),
            guardrail_passed=entity.guardrail_passed,
            model_version_id=entity.model_version_id,
            prompt_version_id=entity.prompt_version_id,
            llm_request_log_id=entity.llm_request_log_id,
        )

    async def list_for_conversation(self, conversation_id: UUID) -> list[Answer]:
        result = await self._session.execute(
            select(AnswerModel)
            .where(AnswerModel.conversation_id == conversation_id)
            .order_by(AnswerModel.created_at.desc())
        )
        return [self._to_entity(model) for model in result.scalars().all()]
