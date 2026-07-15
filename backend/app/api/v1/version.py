"""Version endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import get_settings_dependency
from app.api.schemas.health import VersionResponse
from app.core.config import Settings

router = APIRouter(tags=["version"])


@router.get("/version", response_model=VersionResponse)
async def get_version(
    settings: Annotated[Settings, Depends(get_settings_dependency)],
) -> VersionResponse:
    """Return the running application's name, version, and environment."""

    return VersionResponse(
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env.value,
    )
