"""Pydantic request/response DTOs for the Feature Flags API
(`API_SPEC.md` §11: `/admin/flags`).

Mapping to/from the application-layer dataclasses in
`app.modules.feature_flags.application.dtos` happens in `router.py` —
schemas here never leak into the application layer (CODING_STANDARDS.md
§16).
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class FlagAssignmentSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    targeting_key: str
    enabled: bool


class FeatureFlagResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    key: str
    description: str
    default_enabled: bool
    assignments: list[FlagAssignmentSchema]
    created_at: datetime
    updated_at: datetime


class UpsertFeatureFlagRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1, max_length=2000)
    default_enabled: bool = False


class SetFlagAssignmentRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool
