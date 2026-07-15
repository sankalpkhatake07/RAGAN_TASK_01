"""SQLAlchemy ORM models for the AI Platform module's six tables
(`AI_PLATFORM.md` §1/§2, `docs/DATABASE.md`).
"""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import JSON, Boolean, ForeignKey, Index, Numeric, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.modules.ai_platform.domain.enums import ApprovalStatus, PromptCategory, RolloutStatus
from app.shared.utils.id_utils import generate_entity_id


class AIModelModel(Base):
    __tablename__ = "models"
    __table_args__ = (UniqueConstraint("name", "provider", name="uq_models_name_provider"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    name: Mapped[str]
    provider: Mapped[str]
    capability_tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ModelVersionModel(Base):
    __tablename__ = "model_versions"
    __table_args__ = (
        UniqueConstraint("model_id", "version_label", name="uq_model_versions_model_id_label"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    model_id: Mapped[UUID] = mapped_column(ForeignKey("models.id", ondelete="CASCADE"))
    version_label: Mapped[str]
    cost_per_1k_tokens: Mapped[Decimal] = mapped_column(Numeric(12, 6))
    status: Mapped[str] = mapped_column(default=RolloutStatus.SHADOW.value)
    promoted_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PromptTemplateModel(Base):
    __tablename__ = "prompt_templates"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    key: Mapped[str] = mapped_column(unique=True)
    description: Mapped[str]
    category: Mapped[str] = mapped_column(default=PromptCategory.QUESTION_ANSWERING.value)
    target_capability_tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PromptVersionModel(Base):
    __tablename__ = "prompt_versions"
    __table_args__ = (
        UniqueConstraint(
            "template_id", "version_label", name="uq_prompt_versions_template_id_label"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    template_id: Mapped[UUID] = mapped_column(ForeignKey("prompt_templates.id", ondelete="CASCADE"))
    version_label: Mapped[str]
    body: Mapped[str]
    status: Mapped[str] = mapped_column(default=RolloutStatus.SHADOW.value)
    promoted_at: Mapped[datetime | None] = mapped_column(nullable=True)
    approval_status: Mapped[str] = mapped_column(default=ApprovalStatus.PENDING.value)
    approved_by: Mapped[UUID | None] = mapped_column(nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PromptVariableModel(Base):
    __tablename__ = "prompt_variables"
    __table_args__ = (
        UniqueConstraint(
            "prompt_version_id", "name", name="uq_prompt_variables_prompt_version_id_name"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    prompt_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("prompt_versions.id", ondelete="CASCADE")
    )
    name: Mapped[str]
    is_required: Mapped[bool] = mapped_column(Boolean, default=True)
    default_value: Mapped[str | None] = mapped_column(nullable=True)
    description: Mapped[str | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PromptAuditEntryModel(Base):
    __tablename__ = "prompt_audit"
    __table_args__ = (Index("ix_prompt_audit_template_id_created_at", "template_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    template_id: Mapped[UUID] = mapped_column(ForeignKey("prompt_templates.id", ondelete="CASCADE"))
    version_id: Mapped[UUID | None] = mapped_column(nullable=True)
    action: Mapped[str]
    actor_id: Mapped[UUID]
    previous_status: Mapped[str | None] = mapped_column(nullable=True)
    new_status: Mapped[str | None] = mapped_column(nullable=True)
    diff: Mapped[str | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
