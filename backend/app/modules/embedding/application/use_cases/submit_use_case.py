"""Submit a chunking job's output for embedding (design explanation —
REST APIs: "Index Document").

Reuses chunking's already-published `GetProcessingJobUseCase` for both
the ownership check and the "is the source actually ready" check, the
same cross-module reuse pattern chunking itself established against OCR.
"""

from app.application.use_case import UseCase
from app.core.config import Settings
from app.domain.audit_log_entry import AuditLogEntry
from app.domain.ports.queue_port import QueuePort
from app.modules.chunking.application.dtos import GetProcessingJobRequest
from app.modules.chunking.application.use_cases.get_use_case import GetProcessingJobUseCase
from app.modules.embedding.application.dtos import EmbeddingJobSummary, SubmitEmbeddingJobRequest
from app.modules.embedding.application.mapping import to_job_summary
from app.modules.embedding.application.services import get_or_create_active_version
from app.modules.embedding.domain.entities import EmbeddingJob
from app.modules.embedding.domain.enums import AuditAction
from app.modules.embedding.domain.exceptions import (
    EmbeddingVersionNotFoundError,
    SourceNotReadyError,
)
from app.modules.embedding.infrastructure.task_names import PROCESS_EMBEDDING_JOB_TASK
from app.modules.embedding.infrastructure.unit_of_work import EmbeddingUnitOfWork

_READY_CHUNKING_STATUSES = {"completed", "degraded"}


class SubmitEmbeddingJobUseCase(UseCase[SubmitEmbeddingJobRequest, EmbeddingJobSummary]):
    def __init__(
        self,
        uow: EmbeddingUnitOfWork,
        chunking_get_use_case: GetProcessingJobUseCase,
        queue: QueuePort,
        settings: Settings,
    ) -> None:
        self._uow = uow
        self._chunking_get_use_case = chunking_get_use_case
        self._queue = queue
        self._settings = settings

    async def execute(self, request: SubmitEmbeddingJobRequest) -> EmbeddingJobSummary:
        chunking_detail = await self._chunking_get_use_case.execute(
            GetProcessingJobRequest(
                job_id=request.processing_job_id,
                actor_id=request.actor_id,
                tenant_id=request.tenant_id,
                can_view_any=False,
            )
        )
        if chunking_detail.job.status not in _READY_CHUNKING_STATUSES:
            raise SourceNotReadyError(
                f"Processing job {request.processing_job_id} is not yet in an "
                f"embeddable state (status={chunking_detail.job.status!r})"
            )

        async with self._uow:
            if request.embedding_version_id is not None:
                version = await self._uow.versions.get_by_id(request.embedding_version_id)
                if version is None:
                    raise EmbeddingVersionNotFoundError(
                        f"Embedding version {request.embedding_version_id} not found"
                    )
            else:
                version = await get_or_create_active_version(self._uow, self._settings)

            job = await self._uow.jobs.add(
                EmbeddingJob(
                    tenant_id=request.tenant_id,
                    processing_job_id=request.processing_job_id,
                    embedding_version_id=version.id,
                    created_by=request.actor_id,
                )
            )
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=request.tenant_id,
                    actor_id=request.actor_id,
                    action=AuditAction.JOB_SUBMITTED.value,
                    target_type="embedding_job",
                    target_id=job.id,
                )
            )
            await self._uow.commit()

        await self._queue.enqueue(PROCESS_EMBEDDING_JOB_TASK, {"embedding_job_id": str(job.id)})
        return to_job_summary(job)
