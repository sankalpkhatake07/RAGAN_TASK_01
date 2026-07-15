"""SQLAlchemy ORM model for `answers` — the first real FK target for
`llm_requests.answer_id` (nullable and FK-less since Milestone 9).
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, Boolean, Float, Index, func
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.shared.utils.id_utils import generate_entity_id


class AnswerModel(Base):
    __tablename__ = "answers"
    __table_args__ = (
        Index("ix_answers_conversation_id_created_at", "conversation_id", "created_at"),
        Index("ix_answers_user_id", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    conversation_id: Mapped[UUID]
    user_id: Mapped[UUID]
    tenant_id: Mapped[UUID | None] = mapped_column(nullable=True)
    question_text: Mapped[str]
    answer_text: Mapped[str]
    formatted_markdown: Mapped[str]
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    confidence_score: Mapped[float] = mapped_column(Float)
    grounding_score: Mapped[float] = mapped_column(Float)
    guardrail_flags: Mapped[list[str]] = mapped_column(JSON, default=list)
    guardrail_passed: Mapped[bool] = mapped_column(Boolean, default=True)
    model_version_id: Mapped[UUID | None] = mapped_column(nullable=True)
    prompt_version_id: Mapped[UUID | None] = mapped_column(nullable=True)
    llm_request_log_id: Mapped[UUID | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
