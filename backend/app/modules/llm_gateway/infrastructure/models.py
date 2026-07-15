"""SQLAlchemy ORM model for the `llm_requests` table
(`DATABASE.md` — Cost Tracking + Token Accounting + Latency Tracking)."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Boolean, Index, Integer, Numeric, func
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.shared.utils.id_utils import generate_entity_id


class LLMRequestLogModel(Base):
    __tablename__ = "llm_requests"
    __table_args__ = (
        Index("ix_llm_requests_provider_created_at", "provider", "created_at"),
        Index("ix_llm_requests_model_model_version_id", "model", "model_version_id"),
        Index("ix_llm_requests_tenant_id_created_at", "tenant_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    tenant_id: Mapped[UUID | None] = mapped_column(nullable=True)
    actor_id: Mapped[UUID | None] = mapped_column(nullable=True)
    provider: Mapped[str]
    model: Mapped[str]
    model_version_id: Mapped[UUID | None] = mapped_column(nullable=True)
    prompt_version_id: Mapped[UUID | None] = mapped_column(nullable=True)
    answer_id: Mapped[UUID | None] = mapped_column(nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer)
    completion_tokens: Mapped[int] = mapped_column(Integer)
    total_tokens: Mapped[int] = mapped_column(Integer)
    tokens_estimated: Mapped[bool] = mapped_column(Boolean, default=False)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6))
    latency_ms: Mapped[int] = mapped_column(Integer)
    status: Mapped[str]
    cache_hit: Mapped[bool] = mapped_column(Boolean, default=False)
    fallback_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
