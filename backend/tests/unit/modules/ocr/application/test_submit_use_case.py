"""Unit tests for `SubmitOCRJobUseCase` against in-memory fakes."""

from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.enums import ProcessingStatus
from app.domain.ports.virus_scan_port import ScanVerdict
from app.modules.ocr.application.dtos import SubmitOCRJobRequest
from app.modules.ocr.application.use_cases.submit_use_case import SubmitOCRJobUseCase
from app.modules.ocr.domain.exceptions import (
    FileTooLargeError,
    MalwareDetectedError,
    UnsupportedFileTypeError,
)
from tests.unit.modules.ocr.application.fakes import (
    FakeObjectStoragePort,
    FakeOCRProcessingQueuePort,
    FakeOCRUnitOfWork,
    FakeVirusScanPort,
)

_PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _use_case(
    *, max_upload_size_bytes: int = 15 * 1024 * 1024, virus_verdict: ScanVerdict = ScanVerdict.CLEAN
) -> tuple[SubmitOCRJobUseCase, FakeOCRUnitOfWork, FakeOCRProcessingQueuePort]:
    uow = FakeOCRUnitOfWork()
    queue = FakeOCRProcessingQueuePort()
    use_case = SubmitOCRJobUseCase(
        uow,
        FakeObjectStoragePort(),
        FakeVirusScanPort(verdict=virus_verdict),
        queue,
        max_upload_size_bytes=max_upload_size_bytes,
    )
    return use_case, uow, queue


async def test_submit_creates_a_queued_job_and_enqueues_processing() -> None:
    use_case, uow, queue = _use_case()

    result = await use_case.execute(
        SubmitOCRJobRequest(
            actor_id=uuid4(),
            tenant_id=None,
            file_content=_PNG_BYTES,
            file_name="doubt.png",
            declared_content_type="image/png",
        )
    )

    assert result.status == ProcessingStatus.QUEUED.value
    assert uow.committed is True
    assert len(queue.enqueued) == 1
    assert uow.audit_logs.entries[0].action == "ocr.job_submitted"


async def test_submit_rejects_oversized_file() -> None:
    use_case, _, _ = _use_case(max_upload_size_bytes=10)

    with pytest.raises(FileTooLargeError):
        await use_case.execute(
            SubmitOCRJobRequest(
                actor_id=uuid4(),
                tenant_id=None,
                file_content=_PNG_BYTES,
                file_name="doubt.png",
                declared_content_type="image/png",
            )
        )


async def test_submit_rejects_unrecognized_file_type() -> None:
    use_case, _, _ = _use_case()

    with pytest.raises(UnsupportedFileTypeError):
        await use_case.execute(
            SubmitOCRJobRequest(
                actor_id=uuid4(),
                tenant_id=None,
                file_content=b"not a real image",
                file_name="doubt.txt",
                declared_content_type="text/plain",
            )
        )


async def test_submit_rejects_and_audits_malware() -> None:
    use_case, uow, queue = _use_case(virus_verdict=ScanVerdict.INFECTED)

    with pytest.raises(MalwareDetectedError):
        await use_case.execute(
            SubmitOCRJobRequest(
                actor_id=uuid4(),
                tenant_id=None,
                file_content=_PNG_BYTES,
                file_name="doubt.png",
                declared_content_type="image/png",
            )
        )

    assert uow.audit_logs.entries[0].action == "ocr.malware_detected"
    assert queue.enqueued == []


async def test_submit_short_circuits_to_cached_result_for_identical_hash() -> None:
    use_case, uow, queue = _use_case()
    request = SubmitOCRJobRequest(
        actor_id=uuid4(),
        tenant_id=None,
        file_content=_PNG_BYTES,
        file_name="doubt.png",
        declared_content_type="image/png",
    )

    first = await use_case.execute(request)
    async with uow:
        job = await uow.jobs.get_by_id(first.id)
        assert job is not None
        job.start_processing(pages_total=1)
        job.complete(
            overall_confidence=Decimal("0.9"),
            language_detected="en",
            engine_used=["tesseract"],
            warnings=[],
            degraded=False,
        )
        await uow.jobs.save(job)
        await uow.commit()

    second = await use_case.execute(request)
    assert second.id == first.id
    assert len(queue.enqueued) == 1  # only the first submission enqueued processing


async def test_submit_does_not_return_another_users_cached_job() -> None:
    """A regression test for a real cross-user isolation bug found during
    integration testing: two different users uploading byte-identical
    content (e.g. the same textbook page) must never have the second
    user silently handed the first user's private job/result."""

    use_case, uow, queue = _use_case()
    first_user = uuid4()
    second_user = uuid4()

    first = await use_case.execute(
        SubmitOCRJobRequest(
            actor_id=first_user,
            tenant_id=None,
            file_content=_PNG_BYTES,
            file_name="doubt.png",
            declared_content_type="image/png",
        )
    )
    async with uow:
        job = await uow.jobs.get_by_id(first.id)
        assert job is not None
        job.start_processing(pages_total=1)
        job.complete(
            overall_confidence=Decimal("0.9"),
            language_detected="en",
            engine_used=["tesseract"],
            warnings=[],
            degraded=False,
        )
        await uow.jobs.save(job)
        await uow.commit()

    second = await use_case.execute(
        SubmitOCRJobRequest(
            actor_id=second_user,
            tenant_id=None,
            file_content=_PNG_BYTES,
            file_name="doubt.png",
            declared_content_type="image/png",
        )
    )

    assert second.id != first.id
    async with uow:
        second_job = await uow.jobs.get_by_id(second.id)
        assert second_job is not None
        assert second_job.user_id == second_user
    assert len(queue.enqueued) == 2  # both submissions triggered their own processing
