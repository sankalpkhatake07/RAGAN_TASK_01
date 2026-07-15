"""Health, readiness, and liveness endpoints (API_SPEC.md §12, FR-15).

`/health/live` never touches a dependency — it only proves the process is
running and answering requests, which is what a Kubernetes liveness probe
should check (a slow dependency should not cause the orchestrator to kill
and restart a healthy process). `/health/ready` checks every dependency
and is what gates traffic admission (ARCHITECTURE.md §20).
"""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text

from app.api.dependencies import get_container
from app.api.schemas.health import (
    DependencyCheck,
    DependencyStatus,
    LivenessResponse,
    ReadinessResponse,
)
from app.core.container import Container
from app.core.logging import get_logger
from app.infrastructure.cache.redis_client import ping_redis
from app.infrastructure.vectorstore.qdrant_client import ping_qdrant

logger = get_logger(__name__)

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", response_model=LivenessResponse)
async def liveness() -> LivenessResponse:
    """Liveness probe: the process is up and serving requests."""

    return LivenessResponse()


async def _check_database(container: Container) -> DependencyCheck:
    try:
        async with container.db_session_factory() as session:
            await session.execute(text("SELECT 1"))
        return DependencyCheck(name="postgresql", status=DependencyStatus.UP)
    except Exception as exc:  # noqa: BLE001 — readiness probes must not raise
        logger.warning("readiness_check_failed", dependency="postgresql", error=str(exc))
        return DependencyCheck(name="postgresql", status=DependencyStatus.DOWN, detail=str(exc))


async def _check_redis(container: Container) -> DependencyCheck:
    try:
        await ping_redis(container.redis_client)
        return DependencyCheck(name="redis", status=DependencyStatus.UP)
    except Exception as exc:  # noqa: BLE001 — readiness probes must not raise
        logger.warning("readiness_check_failed", dependency="redis", error=str(exc))
        return DependencyCheck(name="redis", status=DependencyStatus.DOWN, detail=str(exc))


async def _check_qdrant(container: Container) -> DependencyCheck:
    try:
        await ping_qdrant(container.qdrant_client)
        return DependencyCheck(name="qdrant", status=DependencyStatus.UP)
    except Exception as exc:  # noqa: BLE001 — readiness probes must not raise
        logger.warning("readiness_check_failed", dependency="qdrant", error=str(exc))
        return DependencyCheck(name="qdrant", status=DependencyStatus.DOWN, detail=str(exc))


@router.get("/ready", response_model=ReadinessResponse)
async def readiness(
    response: Response, container: Annotated[Container, Depends(get_container)]
) -> ReadinessResponse:
    """Readiness probe: every backing dependency (DB, Redis, Qdrant) is reachable.

    Returns HTTP 503 (not 200) when any dependency is down, so the
    orchestrator's readiness gate (ARCHITECTURE.md §20) actually removes
    this instance from traffic rotation rather than reading a 200 with a
    "down" body it doesn't inspect.
    """

    # Run independently of one another — sequential awaits would needlessly
    # triple this probe's latency (each check pays its own round trip), and
    # Kubernetes calls this endpoint frequently.
    checks = list(
        await asyncio.gather(
            _check_database(container),
            _check_redis(container),
            _check_qdrant(container),
        )
    )
    is_ready = all(check.status == DependencyStatus.UP for check in checks)
    response.status_code = status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status=DependencyStatus.UP if is_ready else DependencyStatus.DOWN,
        dependencies=checks,
    )
