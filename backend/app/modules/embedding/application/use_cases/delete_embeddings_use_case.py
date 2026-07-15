"""Delete every embedding produced for a processing job — across every
embedding version it was ever indexed under (design explanation §4 —
"Delete Embeddings")."""

from collections import defaultdict
from uuid import UUID

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.chunking.application.dtos import GetProcessingJobRequest
from app.modules.chunking.application.use_cases.get_use_case import GetProcessingJobUseCase
from app.modules.embedding.application.dtos import DeleteEmbeddingsRequest, DeleteEmbeddingsResult
from app.modules.embedding.domain.enums import AuditAction
from app.modules.embedding.infrastructure.qdrant_collection_manager import QdrantCollectionManager
from app.modules.embedding.infrastructure.unit_of_work import EmbeddingUnitOfWork


class DeleteEmbeddingsUseCase(UseCase[DeleteEmbeddingsRequest, DeleteEmbeddingsResult]):
    def __init__(
        self,
        uow: EmbeddingUnitOfWork,
        chunking_get_use_case: GetProcessingJobUseCase,
        qdrant_manager: QdrantCollectionManager,
    ) -> None:
        self._uow = uow
        self._chunking_get_use_case = chunking_get_use_case
        self._qdrant_manager = qdrant_manager

    async def execute(self, request: DeleteEmbeddingsRequest) -> DeleteEmbeddingsResult:
        # Ownership check reuses chunking's own rule — a caller may only
        # delete embeddings for a processing job they could otherwise read.
        await self._chunking_get_use_case.execute(
            GetProcessingJobRequest(
                job_id=request.processing_job_id,
                actor_id=request.actor_id,
                tenant_id=request.tenant_id,
                can_view_any=False,
            )
        )

        async with self._uow:
            existing = await self._uow.embeddings.list_for_processing_job(request.processing_job_id)
            versions = {v.id: v for v in await self._uow.versions.list_all()}

        by_version: dict[UUID, list[UUID]] = defaultdict(list)
        for embedding in existing:
            by_version[embedding.embedding_version_id].append(embedding.qdrant_point_id)

        for version_id, point_ids in by_version.items():
            version = versions.get(version_id)
            if version is not None:
                await self._qdrant_manager.delete_points(
                    version.collection_name, point_ids=point_ids
                )

        async with self._uow:
            await self._uow.embeddings.delete_many([e.id for e in existing])
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=request.tenant_id,
                    actor_id=request.actor_id,
                    action=AuditAction.EMBEDDINGS_DELETED.value,
                    target_type="processing_job",
                    target_id=request.processing_job_id,
                    metadata={"deleted_count": str(len(existing))},
                )
            )
            await self._uow.commit()

        return DeleteEmbeddingsResult(deleted_count=len(existing))
