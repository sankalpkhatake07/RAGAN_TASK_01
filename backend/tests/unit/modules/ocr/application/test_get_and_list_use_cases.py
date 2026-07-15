"""Unit tests for `GetOCRJobUseCase` and `ListOCRJobsUseCase`."""

from uuid import uuid4

import pytest

from app.modules.ocr.application.dtos import GetOCRJobRequest, ListOCRJobsRequest
from app.modules.ocr.application.use_cases.get_use_case import GetOCRJobUseCase
from app.modules.ocr.application.use_cases.list_use_case import ListOCRJobsUseCase
from app.modules.ocr.domain.entities import OCRJob
from app.modules.ocr.domain.enums import SourceFileType
from app.modules.ocr.domain.exceptions import OCRJobNotFoundError
from tests.unit.modules.ocr.application.fakes import FakeOCRUnitOfWork


def _job(**overrides: object) -> OCRJob:
    defaults: dict[str, object] = dict(
        user_id=uuid4(),
        source_file_type=SourceFileType.PNG,
        source_storage_key="k",
        source_mime_type="image/png",
        source_file_size_bytes=10,
        source_sha256_hash="a" * 64,
    )
    defaults.update(overrides)
    return OCRJob(**defaults)  # type: ignore[arg-type]


async def test_get_returns_job_for_owner() -> None:
    uow = FakeOCRUnitOfWork()
    owner_id = uuid4()
    job = _job(user_id=owner_id)
    await uow.jobs.add(job)

    result = await GetOCRJobUseCase(uow).execute(
        GetOCRJobRequest(job_id=job.id, actor_id=owner_id, tenant_id=None, can_view_any=False)
    )
    assert result.job.id == job.id


async def test_get_raises_not_found_for_non_owner_without_view_any() -> None:
    uow = FakeOCRUnitOfWork()
    job = _job(user_id=uuid4())
    await uow.jobs.add(job)

    with pytest.raises(OCRJobNotFoundError):
        await GetOCRJobUseCase(uow).execute(
            GetOCRJobRequest(job_id=job.id, actor_id=uuid4(), tenant_id=None, can_view_any=False)
        )


async def test_get_allows_non_owner_with_view_any_permission() -> None:
    uow = FakeOCRUnitOfWork()
    job = _job(user_id=uuid4())
    await uow.jobs.add(job)

    result = await GetOCRJobUseCase(uow).execute(
        GetOCRJobRequest(job_id=job.id, actor_id=uuid4(), tenant_id=None, can_view_any=True)
    )
    assert result.job.id == job.id


async def test_get_raises_not_found_for_unknown_job() -> None:
    uow = FakeOCRUnitOfWork()
    with pytest.raises(OCRJobNotFoundError):
        await GetOCRJobUseCase(uow).execute(
            GetOCRJobRequest(job_id=uuid4(), actor_id=uuid4(), tenant_id=None, can_view_any=False)
        )


async def test_list_returns_only_the_requesting_users_jobs() -> None:
    uow = FakeOCRUnitOfWork()
    owner_id = uuid4()
    await uow.jobs.add(_job(user_id=owner_id))
    await uow.jobs.add(_job(user_id=uuid4()))

    results = await ListOCRJobsUseCase(uow).execute(
        ListOCRJobsRequest(actor_id=owner_id, tenant_id=None, can_view_any=False)
    )
    assert len(results) == 1
