from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, Index, func
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.shared.utils.id_utils import generate_entity_id


class QuestionModel(Base):
    __tablename__ = "questions"
    __table_args__ = (
        Index("ix_questions_user_id_created_at", "user_id", "created_at"),
        Index("ix_questions_conversation_id", "conversation_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    user_id: Mapped[UUID]
    tenant_id: Mapped[UUID | None] = mapped_column(nullable=True)
    conversation_id: Mapped[UUID]
    source: Mapped[str]
    status: Mapped[str]
    question_text: Mapped[str | None] = mapped_column(nullable=True)
    source_ocr_job_id: Mapped[UUID | None] = mapped_column(nullable=True)
    answer_id: Mapped[UUID | None] = mapped_column(nullable=True)
    is_bookmarked: Mapped[bool] = mapped_column(Boolean, default=False)
    is_favorited: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class QuestionFeedbackModel(Base):
    __tablename__ = "question_feedback"
    __table_args__ = (Index("ix_question_feedback_question_id", "question_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    question_id: Mapped[UUID]
    user_id: Mapped[UUID]
    sentiment: Mapped[str]
    comment: Mapped[str | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
