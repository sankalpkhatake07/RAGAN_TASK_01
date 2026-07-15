"""S3-compatible `ObjectStoragePort` adapter (`ARCHITECTURE.md` §21/§23).

Works against AWS S3 or any S3-compatible endpoint (MinIO, Cloudflare R2)
by pointing `Settings.object_storage_s3_endpoint_url` at the target — the
domain/application layers never know which. Uses `aioboto3` (not the
sync `boto3`) since "everything async" (CODING_STANDARDS.md) applies to
this adapter the same as every other I/O-bound one.
"""

from typing import Any

import aioboto3
from botocore.exceptions import ClientError

from app.domain.ports.object_storage_port import (
    ObjectNotFoundError,
    ObjectStoragePort,
    StoredObjectRef,
)


class S3CompatibleStorageAdapter(ObjectStoragePort):
    def __init__(
        self,
        *,
        bucket: str,
        region: str,
        endpoint_url: str | None,
        access_key_id: str | None,
        secret_access_key: str | None,
    ) -> None:
        self._bucket = bucket
        self._session = aioboto3.Session(
            region_name=region,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
        )
        self._endpoint_url = endpoint_url

    def _client(self) -> Any:
        # `aioboto3`'s dynamically-generated client has no static type
        # (§ pyproject.toml's documented `ignore_missing_imports` override
        # for this SDK) — `Any` is the one permitted boundary exception
        # per CODING_STANDARDS.md §10, confined to this single method.
        return self._session.client("s3", endpoint_url=self._endpoint_url)

    async def upload(self, key: str, content: bytes, *, content_type: str) -> StoredObjectRef:
        async with self._client() as client:
            await client.put_object(
                Bucket=self._bucket, Key=key, Body=content, ContentType=content_type
            )
        return StoredObjectRef(key=key, size_bytes=len(content))

    async def download(self, key: str) -> bytes:
        async with self._client() as client:
            try:
                response = await client.get_object(Bucket=self._bucket, Key=key)
            except ClientError as exc:
                error_code = exc.response.get("Error", {}).get("Code")
                if error_code in {"NoSuchKey", "404"}:
                    raise ObjectNotFoundError(key) from exc
                raise
            async with response["Body"] as stream:
                content: bytes = await stream.read()
                return content

    async def generate_signed_url(self, key: str, *, expires_in_seconds: int) -> str:
        async with self._client() as client:
            url: str = await client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": key},
                ExpiresIn=expires_in_seconds,
            )
            return url

    async def delete(self, key: str) -> None:
        async with self._client() as client:
            await client.delete_object(Bucket=self._bucket, Key=key)

    async def exists(self, key: str) -> bool:
        async with self._client() as client:
            try:
                await client.head_object(Bucket=self._bucket, Key=key)
                return True
            except ClientError as exc:
                error_code = exc.response.get("Error", {}).get("Code")
                if error_code in {"404", "NoSuchKey"}:
                    return False
                raise
