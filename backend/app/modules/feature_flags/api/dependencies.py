"""FastAPI `Depends` providers for the Feature Flags module.

Every use case is constructed here, per request, from the composition
root's adapters (`app.core.container.Container`) — routers depend on
these functions, never on a concrete adapter or the container itself
(ARCHITECTURE.md §6). Mirrors `app.modules.identity.api.dependencies`'s
established pattern.
"""

from typing import Annotated

from fastapi import Depends

from app.api.dependencies import get_container
from app.core.container import Container
from app.modules.feature_flags.application.use_cases.flag_use_cases import (
    GetFeatureFlagUseCase,
    ListFeatureFlagsUseCase,
    RemoveFlagAssignmentUseCase,
    SetFlagAssignmentUseCase,
    UpsertFeatureFlagUseCase,
)
from app.modules.feature_flags.infrastructure.unit_of_work import FeatureFlagsUnitOfWork

ContainerDep = Annotated[Container, Depends(get_container)]


def get_feature_flags_uow(container: ContainerDep) -> FeatureFlagsUnitOfWork:
    return FeatureFlagsUnitOfWork(container.db_session_factory)


FeatureFlagsUowDep = Annotated[FeatureFlagsUnitOfWork, Depends(get_feature_flags_uow)]


def get_upsert_feature_flag_use_case(
    uow: FeatureFlagsUowDep, container: ContainerDep
) -> UpsertFeatureFlagUseCase:
    return UpsertFeatureFlagUseCase(uow, container.feature_flag_port)


def get_set_flag_assignment_use_case(
    uow: FeatureFlagsUowDep, container: ContainerDep
) -> SetFlagAssignmentUseCase:
    return SetFlagAssignmentUseCase(uow, container.feature_flag_port)


def get_remove_flag_assignment_use_case(
    uow: FeatureFlagsUowDep, container: ContainerDep
) -> RemoveFlagAssignmentUseCase:
    return RemoveFlagAssignmentUseCase(uow, container.feature_flag_port)


def get_get_feature_flag_use_case(uow: FeatureFlagsUowDep) -> GetFeatureFlagUseCase:
    return GetFeatureFlagUseCase(uow)


def get_list_feature_flags_use_case(uow: FeatureFlagsUowDep) -> ListFeatureFlagsUseCase:
    return ListFeatureFlagsUseCase(uow)
