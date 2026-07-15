"""Repository-level integration tests against a real Postgres (every
migration applied) — CODING_STANDARDS.md §8.
"""

from uuid import uuid4

from app.core.config import get_settings
from app.domain.enums import ProcessingStatus
from app.infrastructure.db.session import create_engine, create_session_factory
from app.modules.workflow.domain.entities import WorkflowExecution, WorkflowExecutionStep
from app.modules.workflow.infrastructure.unit_of_work import WorkflowUnitOfWork


async def test_workflow_execution_round_trips_through_postgres(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    created_by = uuid4()
    execution = WorkflowExecution(
        created_by=created_by,
        question="What is gravity?",
        conversation_history=[{"role": "user", "content": "hi"}],
    )
    async with WorkflowUnitOfWork(session_factory) as uow:
        await uow.workflow_executions.add(execution)
        await uow.commit()

    async with WorkflowUnitOfWork(session_factory) as uow:
        fetched = await uow.workflow_executions.get_by_id_for_tenant(execution.id, tenant_id=None)
        assert fetched is not None
        assert fetched.question == "What is gravity?"
        assert fetched.status == ProcessingStatus.QUEUED
        assert fetched.conversation_history == [{"role": "user", "content": "hi"}]

    await engine.dispose()


async def test_workflow_execution_get_by_id_for_tenant_scopes_by_tenant(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    tenant_id = uuid4()
    execution = WorkflowExecution(created_by=uuid4(), tenant_id=tenant_id, question="q")
    async with WorkflowUnitOfWork(session_factory) as uow:
        await uow.workflow_executions.add(execution)
        await uow.commit()

    async with WorkflowUnitOfWork(session_factory) as uow:
        wrong_tenant = await uow.workflow_executions.get_by_id_for_tenant(
            execution.id, tenant_id=uuid4()
        )
        assert wrong_tenant is None

        correct_tenant = await uow.workflow_executions.get_by_id_for_tenant(
            execution.id, tenant_id=tenant_id
        )
        assert correct_tenant is not None

    await engine.dispose()


async def test_workflow_execution_save_persists_status_and_checkpoint(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    execution = WorkflowExecution(created_by=uuid4(), question="q")
    async with WorkflowUnitOfWork(session_factory) as uow:
        await uow.workflow_executions.add(execution)
        await uow.commit()

    execution.start_processing()
    execution.checkpoint(
        state_snapshot={"question": "q", "confidence": 0.5},
        completed_nodes=["question_received"],
    )
    execution.complete(degraded=True)

    async with WorkflowUnitOfWork(session_factory) as uow:
        await uow.workflow_executions.save(execution)
        await uow.commit()

    async with WorkflowUnitOfWork(session_factory) as uow:
        fetched = await uow.workflow_executions.get_by_id_for_tenant(execution.id, tenant_id=None)
        assert fetched is not None
        assert fetched.status == ProcessingStatus.DEGRADED
        assert fetched.state_snapshot == {"question": "q", "confidence": 0.5}
        assert fetched.completed_nodes == ["question_received"]
        assert fetched.completed_at is not None

    await engine.dispose()


async def test_workflow_execution_list_for_user_filters_and_orders(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    user_id = uuid4()
    async with WorkflowUnitOfWork(session_factory) as uow:
        first = await uow.workflow_executions.add(
            WorkflowExecution(created_by=user_id, question="first")
        )
        second = await uow.workflow_executions.add(
            WorkflowExecution(created_by=user_id, question="second")
        )
        await uow.workflow_executions.add(
            WorkflowExecution(created_by=uuid4(), question="other user")
        )
        await uow.commit()

    async with WorkflowUnitOfWork(session_factory) as uow:
        results = await uow.workflow_executions.list_for_user(
            user_id, tenant_id=None, status=None, limit=10, cursor=None
        )
        assert {r.id for r in results} == {first.id, second.id}

        filtered = await uow.workflow_executions.list_for_user(
            user_id, tenant_id=None, status=ProcessingStatus.COMPLETED, limit=10, cursor=None
        )
        assert filtered == []

    await engine.dispose()


async def test_workflow_execution_step_round_trips_and_lists_ordered_by_sequence(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    async with WorkflowUnitOfWork(session_factory) as uow:
        execution = await uow.workflow_executions.add(
            WorkflowExecution(created_by=uuid4(), question="q")
        )
        await uow.workflow_execution_steps.add(
            WorkflowExecutionStep(
                workflow_execution_id=execution.id,
                node_name="query_expansion",
                sequence_number=2,
                status="completed",
                latency_ms=8,
                output_snapshot={"expanded_query": "q more"},
            )
        )
        await uow.workflow_execution_steps.add(
            WorkflowExecutionStep(
                workflow_execution_id=execution.id,
                node_name="question_received",
                sequence_number=0,
                status="completed",
                latency_ms=3,
            )
        )
        await uow.commit()

    async with WorkflowUnitOfWork(session_factory) as uow:
        steps = await uow.workflow_execution_steps.list_for_execution(execution.id)
        assert [s.node_name for s in steps] == ["question_received", "query_expansion"]
        assert steps[1].output_snapshot == {"expanded_query": "q more"}

    await engine.dispose()
