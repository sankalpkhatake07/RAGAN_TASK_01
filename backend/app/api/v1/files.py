"""Signed-URL file-serving route for the local object storage backend.

Only meaningful when `Settings.object_storage_backend == LOCAL`
(`ARCHITECTURE.md` §21) — the S3-compatible backend serves its own
presigned URLs directly against the storage provider, never through this
app. Validates the HMAC-signed token minted by
`LocalFileSystemStorageAdapter.generate_signed_url` before streaming any
byte — there is no direct, unsigned path to a stored object
(`SECURITY.md` §6).
"""

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import Response

from app.core.container import Container
from app.core.logging import get_logger
from app.domain.ports.object_storage_port import ObjectNotFoundError
from app.infrastructure.storage.local_filesystem_adapter import LocalFileSystemStorageAdapter

logger = get_logger(__name__)

router = APIRouter(prefix="/files", tags=["files"])


@router.get("/{token}")
async def serve_signed_file(token: str, request: Request) -> Response:
    container: Container = request.app.state.container
    adapter = container.object_storage
    if not isinstance(adapter, LocalFileSystemStorageAdapter):
        # The S3 backend never routes through this app at all in normal
        # operation; a request reaching here in that configuration means
        # a stale/foreign link, not a valid signed URL for this adapter.
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")

    try:
        key = adapter.verify_signed_token(token)
    except ValueError:
        logger.warning("signed_file_token_rejected")
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found") from None

    try:
        content = await adapter.download(key)
    except ObjectNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found") from None

    return Response(content=content, media_type="application/octet-stream")
