"""Pydantic request/response DTOs for the AI Platform API
(`API_SPEC.md` §11: `/admin/models`, `/admin/prompts`).

Mapping to/from the application-layer dataclasses in
`app.modules.ai_platform.application.dtos` happens in `router.py` —
schemas here never leak into the application layer (CODING_STANDARDS.md
§16). Status fields are plain `str` (not the domain `RolloutStatus` enum),
matching the Identity module's established convention of keeping domain
vocabulary out of the Pydantic boundary layer.
"""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RegisterModelRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    provider: str = Field(min_length=1, max_length=100)
    capability_tags: list[str] = Field(default_factory=list)


class ModelResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    name: str
    provider: str
    capability_tags: list[str]
    created_at: datetime


class RegisterModelVersionRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_label: str = Field(min_length=1, max_length=100)
    cost_per_1k_tokens: Decimal = Field(ge=0)


class ModelVersionResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    model_id: UUID
    version_label: str
    cost_per_1k_tokens: Decimal
    status: str
    promoted_at: datetime | None
    created_at: datetime


class PromoteVersionRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_status: str = Field(min_length=1, max_length=50)


class RegisterPromptTemplateRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=2000)
    category: str = Field(default="question_answering", min_length=1, max_length=50)
    target_capability_tags: list[str] = Field(default_factory=list)


class UpdatePromptTemplateRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str | None = Field(default=None, min_length=1, max_length=2000)
    category: str | None = Field(default=None, min_length=1, max_length=50)
    target_capability_tags: list[str] | None = None


class PromptTemplateResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    key: str
    description: str
    category: str
    target_capability_tags: list[str]
    created_at: datetime


class VariableSpecSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    is_required: bool = True
    default_value: str | None = None
    description: str | None = None


class RegisterPromptVersionRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_label: str = Field(min_length=1, max_length=100)
    body: str = Field(min_length=1)
    variables: list[VariableSpecSchema] = Field(default_factory=list)


class PromptVersionResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    template_id: UUID
    version_label: str
    body: str
    variables: list[VariableSpecSchema]
    status: str
    promoted_at: datetime | None
    approval_status: str
    approved_by: UUID | None
    approved_at: datetime | None
    created_at: datetime


class PreviewPromptVersionRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variables: dict[str, str] = Field(default_factory=dict)


class PreviewPromptVersionResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    missing_required: list[str]
    warnings: list[str]
    estimated_tokens: int


class DiffPromptVersionsResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_label: str
    to_label: str
    diff: str


class PromptAuditEntryResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    template_id: UUID
    version_id: UUID | None
    action: str
    actor_id: UUID
    previous_status: str | None
    new_status: str | None
    diff: str | None
    created_at: datetime
