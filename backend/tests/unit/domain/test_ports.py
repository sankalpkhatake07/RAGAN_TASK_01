"""Contract tests for domain ports.

These exercise a minimal fake implementation of each port to prove the
interface is actually usable end-to-end (correct method signatures,
correct async context-manager protocol), not just that it exists.
"""

from dataclasses import dataclass
from types import TracebackType
from uuid import UUID

from app.domain.base_entity import BaseEntity
from app.domain.ports.feature_flag_port import FeatureFlagPort
from app.domain.ports.repository import RepositoryPort
from app.domain.ports.unit_of_work import UnitOfWorkPort


@dataclass(kw_only=True)
class _SampleEntity(BaseEntity):
    name: str = "sample"


class _InMemoryRepository(RepositoryPort[_SampleEntity]):
    def __init__(self) -> None:
        self._store: dict[UUID, _SampleEntity] = {}

    async def get_by_id(self, entity_id: UUID) -> _SampleEntity | None:
        return self._store.get(entity_id)

    async def add(self, entity: _SampleEntity) -> _SampleEntity:
        self._store[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self._store.pop(entity_id, None)


class _NoOpUnitOfWork(UnitOfWorkPort):
    def __init__(self) -> None:
        self.committed = False
        self.rolled_back = False

    async def __aenter__(self) -> "_NoOpUnitOfWork":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if exc_type is None:
            await self.commit()
        else:
            await self.rollback()

    async def commit(self) -> None:
        self.committed = True

    async def rollback(self) -> None:
        self.rolled_back = True


class _AlwaysOnFeatureFlag(FeatureFlagPort):
    def __init__(self) -> None:
        self.invalidated_keys: list[str] = []

    async def is_enabled(
        self, flag_key: str, *, default: bool = False, targeting_key: str | None = None
    ) -> bool:
        return True

    async def invalidate(self, flag_key: str) -> None:
        self.invalidated_keys.append(flag_key)


async def test_repository_port_contract_round_trips_an_entity() -> None:
    repository = _InMemoryRepository()
    entity = _SampleEntity()

    await repository.add(entity)
    fetched = await repository.get_by_id(entity.id)
    assert fetched == entity

    await repository.delete(entity.id)
    assert await repository.get_by_id(entity.id) is None


async def test_unit_of_work_port_commits_on_clean_exit() -> None:
    uow = _NoOpUnitOfWork()
    async with uow:
        pass
    assert uow.committed is True
    assert uow.rolled_back is False


async def test_unit_of_work_port_rolls_back_on_exception() -> None:
    uow = _NoOpUnitOfWork()
    try:
        async with uow:
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    assert uow.rolled_back is True
    assert uow.committed is False


async def test_feature_flag_port_contract() -> None:
    flag = _AlwaysOnFeatureFlag()
    assert await flag.is_enabled("some.flag", targeting_key="user-1") is True

    await flag.invalidate("some.flag")
    assert flag.invalidated_keys == ["some.flag"]
