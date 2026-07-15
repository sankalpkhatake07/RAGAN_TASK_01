"""Unit tests for `WorkflowExecution`/`WorkflowExecutionStep` — the state
machine driving execution status transitions (start_processing, cancel,
checkpoint, complete, record_failure, resume)."""

from uuid import uuid4

import pytest

from app.domain.enums import ProcessingStatus
from app.modules.workflow.domain.entities import WorkflowExecution, WorkflowExecutionStep


def _execution(**overrides: object) -> WorkflowExecution:
    defaults: dict[str, object] = {
        "created_by": uuid4(),
        "question": "What is gravity?",
    }
    defaults.update(overrides)
    return WorkflowExecution(**defaults)  # type: ignore[arg-type]


def test_new_execution_starts_queued_and_not_cancelled_or_terminal() -> None:
    execution = _execution()

    assert execution.status == ProcessingStatus.QUEUED
    assert execution.is_cancelled is False
    assert execution.is_terminal is False


def test_start_processing_from_queued_transitions_to_processing() -> None:
    execution = _execution()

    execution.start_processing()

    assert execution.status == ProcessingStatus.PROCESSING


def test_start_processing_twice_raises() -> None:
    execution = _execution()
    execution.start_processing()

    with pytest.raises(ValueError, match="Cannot start processing"):
        execution.start_processing()


def test_start_processing_a_cancelled_execution_raises() -> None:
    execution = _execution()
    execution.cancel()

    with pytest.raises(ValueError, match="cancelled"):
        execution.start_processing()


def test_cancel_from_queued_sets_cancelled_at() -> None:
    execution = _execution()

    execution.cancel()

    assert execution.is_cancelled is True
    assert execution.cancelled_at is not None


def test_cancel_a_terminal_execution_raises() -> None:
    execution = _execution()
    execution.start_processing()
    execution.complete(degraded=False)

    with pytest.raises(ValueError, match="terminal status"):
        execution.cancel()


def test_checkpoint_persists_state_snapshot_and_completed_nodes() -> None:
    execution = _execution()

    execution.checkpoint(
        state_snapshot={"question": "What is gravity?"},
        completed_nodes=["question_received", "question_classification"],
    )

    assert execution.state_snapshot == {"question": "What is gravity?"}
    assert execution.completed_nodes == ["question_received", "question_classification"]


def test_complete_not_degraded_sets_completed_status_and_completed_at() -> None:
    execution = _execution()
    execution.start_processing()

    execution.complete(degraded=False)

    assert execution.status == ProcessingStatus.COMPLETED
    assert execution.completed_at is not None
    assert execution.is_terminal is True


def test_complete_degraded_sets_degraded_status() -> None:
    execution = _execution()
    execution.start_processing()

    execution.complete(degraded=True)

    assert execution.status == ProcessingStatus.DEGRADED
    assert execution.is_terminal is True


def test_record_failure_below_max_retries_resets_to_queued() -> None:
    execution = _execution(max_retries=3)
    execution.start_processing()

    exhausted = execution.record_failure("boom")

    assert exhausted is False
    assert execution.status == ProcessingStatus.QUEUED
    assert execution.retry_count == 1
    assert execution.error_message == "boom"


def test_record_failure_exhausting_retries_sets_failed_and_terminal() -> None:
    execution = _execution(max_retries=1)
    execution.start_processing()

    exhausted = execution.record_failure("boom")

    assert exhausted is True
    assert execution.status == ProcessingStatus.FAILED
    assert execution.completed_at is not None
    assert execution.is_terminal is True


def test_resume_from_failed_resets_to_queued_and_clears_error() -> None:
    execution = _execution(max_retries=1)
    execution.start_processing()
    execution.record_failure("boom")

    execution.resume()

    assert execution.status == ProcessingStatus.QUEUED
    assert execution.error_message is None


def test_resume_from_degraded_resets_to_queued() -> None:
    execution = _execution()
    execution.start_processing()
    execution.complete(degraded=True)

    execution.resume()

    assert execution.status == ProcessingStatus.QUEUED


def test_resume_from_a_non_terminal_status_raises() -> None:
    execution = _execution()
    execution.start_processing()

    with pytest.raises(ValueError, match="Cannot resume"):
        execution.resume()


def test_resume_from_completed_raises() -> None:
    execution = _execution()
    execution.start_processing()
    execution.complete(degraded=False)

    with pytest.raises(ValueError, match="Cannot resume"):
        execution.resume()


def test_workflow_execution_step_construction() -> None:
    execution_id = uuid4()

    step = WorkflowExecutionStep(
        workflow_execution_id=execution_id,
        node_name="question_received",
        sequence_number=0,
        status="completed",
        latency_ms=12,
        output_snapshot={"question": "hi"},
    )

    assert step.workflow_execution_id == execution_id
    assert step.node_name == "question_received"
    assert step.sequence_number == 0
    assert step.status == "completed"
    assert step.latency_ms == 12
    assert step.retry_count == 0
    assert step.error_message is None
    assert step.output_snapshot == {"question": "hi"}
