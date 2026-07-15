"""Response DTOs for the health/readiness/liveness/version endpoints (API_SPEC.md §12)."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class DependencyStatus(StrEnum):
    """A single dependency's observed health at readiness-check time."""

    UP = "up"
    DOWN = "down"


class LivenessResponse(BaseModel):
    """`/health/live` response body: process is running, nothing more is checked."""

    model_config = ConfigDict(extra="forbid")

    status: str = "alive"


class DependencyCheck(BaseModel):
    """One dependency's readiness result."""

    model_config = ConfigDict(extra="forbid")

    name: str
    status: DependencyStatus
    detail: str | None = None


class ReadinessResponse(BaseModel):
    """`/health/ready` response body: whether every dependency is reachable."""

    model_config = ConfigDict(extra="forbid")

    status: DependencyStatus
    dependencies: list[DependencyCheck]


class VersionResponse(BaseModel):
    """`/version` response body."""

    model_config = ConfigDict(extra="forbid")

    app_name: str
    version: str
    environment: str
