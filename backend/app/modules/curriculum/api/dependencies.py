from typing import Annotated

from fastapi import Depends

from app.api.dependencies import get_container
from app.core.container import Container
from app.modules.curriculum.application.use_cases.node_use_cases import (
    CreateNodeUseCase,
    DeleteNodeUseCase,
    ListChildrenUseCase,
    UpdateNodeUseCase,
)
from app.modules.curriculum.infrastructure.unit_of_work import CurriculumUnitOfWork

ContainerDep = Annotated[Container, Depends(get_container)]


def get_curriculum_uow(container: ContainerDep) -> CurriculumUnitOfWork:
    return CurriculumUnitOfWork(container.db_session_factory)


CurriculumUowDep = Annotated[CurriculumUnitOfWork, Depends(get_curriculum_uow)]


def get_create_node_use_case(uow: CurriculumUowDep) -> CreateNodeUseCase:
    return CreateNodeUseCase(uow)


def get_update_node_use_case(uow: CurriculumUowDep) -> UpdateNodeUseCase:
    return UpdateNodeUseCase(uow)


def get_delete_node_use_case(uow: CurriculumUowDep) -> DeleteNodeUseCase:
    return DeleteNodeUseCase(uow)


def get_list_children_use_case(uow: CurriculumUowDep) -> ListChildrenUseCase:
    return ListChildrenUseCase(uow)
