"""Repository-level integration tests against a real Postgres (every
migration applied) — CODING_STANDARDS.md §8.
"""

from decimal import Decimal
from uuid import uuid4

from app.core.config import get_settings
from app.domain.enums import ProcessingStatus
from app.infrastructure.db.session import create_engine, create_session_factory
from app.modules.ocr.domain.entities import BoundingBox, OCRJob, OCRPage, OCRRegion, OCRResult
from app.modules.ocr.domain.enums import OCREngine, RegionType, SourceFileType
from app.modules.ocr.infrastructure.unit_of_work import OCRUnitOfWork


def _job(**overrides: object) -> OCRJob:
    defaults: dict[str, object] = dict(
        user_id=uuid4(),
        source_file_type=SourceFileType.PNG,
        source_storage_key="k",
        source_mime_type="image/png",
        source_file_size_bytes=10,
        source_sha256_hash=uuid4().hex + uuid4().hex,
    )
    defaults.update(overrides)
    return OCRJob(**defaults)  # type: ignore[arg-type]


async def test_job_round_trips_through_postgres(_migrated_database: None) -> None:  # noqa: ANN001
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    job = _job()
    async with OCRUnitOfWork(session_factory) as uow:
        await uow.jobs.add(job)
        await uow.commit()

    async with OCRUnitOfWork(session_factory) as uow:
        fetched = await uow.jobs.get_by_id_for_tenant(job.id, tenant_id=None)
        assert fetched is not None
        assert fetched.user_id == job.user_id
        assert fetched.status == ProcessingStatus.QUEUED

    await engine.dispose()


async def test_job_save_persists_mutations(_migrated_database: None) -> None:  # noqa: ANN001
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    job = _job()
    async with OCRUnitOfWork(session_factory) as uow:
        await uow.jobs.add(job)
        await uow.commit()

    async with OCRUnitOfWork(session_factory) as uow:
        fetched = await uow.jobs.get_by_id(job.id)
        assert fetched is not None
        fetched.start_processing(pages_total=2)
        await uow.jobs.save(fetched)
        await uow.commit()

    async with OCRUnitOfWork(session_factory) as uow:
        refetched = await uow.jobs.get_by_id(job.id)
        assert refetched is not None
        assert refetched.status == ProcessingStatus.PROCESSING
        assert refetched.pages_total == 2

    await engine.dispose()


async def test_get_by_source_hash_finds_matching_tenant_scoped_job(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    shared_hash = uuid4().hex + uuid4().hex
    job = _job(source_sha256_hash=shared_hash)
    async with OCRUnitOfWork(session_factory) as uow:
        await uow.jobs.add(job)
        await uow.commit()

    async with OCRUnitOfWork(session_factory) as uow:
        found = await uow.jobs.get_by_source_hash(shared_hash, tenant_id=None)
        assert found is not None
        assert found.id == job.id

        not_found = await uow.jobs.get_by_source_hash(shared_hash, tenant_id=uuid4())
        assert not_found is None

    await engine.dispose()


async def test_page_and_region_persist_and_list_in_reading_order(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    job = _job()
    async with OCRUnitOfWork(session_factory) as uow:
        await uow.jobs.add(job)
        page = await uow.pages.add(
            OCRPage(ocr_job_id=job.id, page_number=1, width_px=400, height_px=300)
        )
        for order in (1, 0):
            await uow.regions.add(
                OCRRegion(
                    ocr_page_id=page.id,
                    region_type=RegionType.PARAGRAPH,
                    text=f"region-{order}",
                    bounding_box=BoundingBox(x0=0.0, y0=0.0, x1=1.0, y1=1.0),
                    confidence=Decimal("0.9"),
                    reading_order=order,
                    engine_used=OCREngine.TESSERACT,
                )
            )
        await uow.commit()

    async with OCRUnitOfWork(session_factory) as uow:
        regions = await uow.regions.list_for_job(job.id)
        assert [r.text for r in regions] == ["region-0", "region-1"]

    await engine.dispose()


async def test_result_is_one_to_one_with_job(_migrated_database: None) -> None:  # noqa: ANN001
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    job = _job()
    async with OCRUnitOfWork(session_factory) as uow:
        await uow.jobs.add(job)
        await uow.results.add(
            OCRResult(
                ocr_job_id=job.id,
                full_text="hello world",
                overall_confidence=Decimal("0.87"),
                language="en",
                page_count=1,
                region_count=1,
                warnings=[],
            )
        )
        await uow.commit()

    async with OCRUnitOfWork(session_factory) as uow:
        result = await uow.results.get_by_job_id(job.id)
        assert result is not None
        assert result.full_text == "hello world"

    await engine.dispose()
