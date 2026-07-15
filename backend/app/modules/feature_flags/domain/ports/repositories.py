"""Repository port for the `FeatureFlag` aggregate.

A single port for the whole aggregate (flag + its assignments) — no
separate port for `FlagAssignment`, which has no independent repository
(CODING_STANDARDS.md §14; see `app.modules.feature_flags.domain.entities`
module docstring for the DDD rationale).
"""

from abc import abstractmethod

from app.domain.ports.repository import RepositoryPort
from app.modules.feature_flags.domain.entities import FeatureFlag


class FeatureFlagRepositoryPort(RepositoryPort[FeatureFlag]):
    @abstractmethod
    async def get_by_key(self, key: str) -> FeatureFlag | None: ...

    @abstractmethod
    async def list_all(self) -> list[FeatureFlag]: ...

    @abstractmethod
    async def save(self, entity: FeatureFlag) -> None:
        """Persist mutations to an already-tracked flag, including its
        current assignment list (added/changed/removed), as a unit."""
