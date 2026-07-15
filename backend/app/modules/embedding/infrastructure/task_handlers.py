"""Registers this module's `QueuePort` task handlers against the
composition root's `TaskRegistry` (`app.core.container.build_container`).

Mirrors `app.modules.chunking.infrastructure.task_handlers` exactly —
this is the one place a future Celery/RabbitMQ/Arq adapter swap touches.
"""

from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.logging import get_logger
from app.modules.chunking.application.use_cases.get_use_case import GetProcessingJobUseCase
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork
from app.modules.embedding.application.use_cases.process_job_use_case import (
    ProcessEmbeddingJobUseCase,
)
from app.modules.embedding.infrastructure.providers.provider_factory import build_provider
from app.modules.embedding.infrastructure.qdrant_collection_manager import QdrantCollectionManager
from app.modules.embedding.infrastructure.task_names import PROCESS_EMBEDDING_JOB_TASK
from app.modules.embedding.infrastructure.unit_of_work import EmbeddingUnitOfWork

if TYPE_CHECKING:
    from app.core.container import Container

logger = get_logger(__name__)


def register_embedding_task_handlers(container: "Container") -> None:
    async def _handle_process_job(payload: dict[str, Any]) -> None:
        embedding_job_id = UUID(payload["embedding_job_id"])

        lookup_uow = EmbeddingUnitOfWork(container.db_session_factory)
        async with lookup_uow:
            job = await lookup_uow.jobs.get_by_id(embedding_job_id)
            if job is None:
                return
            version = await lookup_uow.versions.get_by_id(job.embedding_version_id)
        if version is None:
            return

        provider = build_provider(version, container.settings)
        qdrant_manager = QdrantCollectionManager(container.qdrant_client)
        use_case = ProcessEmbeddingJobUseCase(
            EmbeddingUnitOfWork(container.db_session_factory),
            GetProcessingJobUseCase(ChunkingUnitOfWork(container.db_session_factory)),
            provider,
            qdrant_manager,
            batch_size=container.settings.embedding_batch_size,
        )
        try:
            await use_case.execute(embedding_job_id)
        except Exception:  # noqa: BLE001
            logger.error(
                "embedding_task_handler_crashed",
                embedding_job_id=str(embedding_job_id),
                exc_info=True,
            )

    container.task_registry.register(PROCESS_EMBEDDING_JOB_TASK, _handle_process_job)
