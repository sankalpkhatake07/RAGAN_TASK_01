from abc import abstractmethod
from uuid import UUID

from app.domain.ports.repository import RepositoryPort
from app.modules.curriculum.domain.entities import CurriculumNode
from app.modules.curriculum.domain.enums import CurriculumNodeType


class CurriculumNodeRepositoryPort(RepositoryPort[CurriculumNode]):
    @abstractmethod
    async def save(self, entity: CurriculumNode) -> None: ...

    @abstractmethod
    async def list_children(
        self,
        parent_id: UUID | None,
        *,
        tenant_id: UUID | None,
        node_type: CurriculumNodeType | None = None,
    ) -> list[CurriculumNode]: ...

    @abstractmethod
    async def count_children(self, parent_id: UUID) -> int: ...
