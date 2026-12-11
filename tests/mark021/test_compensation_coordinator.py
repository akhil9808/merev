from __future__ import annotations

import json

import pytest

from core.execution.action_contract import ActionIdentity
from core.execution.action_journal import ActionJournal
from core.execution.compensation_contract import CompensationContract
from core.execution.compensation_coordinator import (
    CompensationCoordinator,
)
from core.kernel.execution.execution_runtime import ExecutionContext


class FakeToolExecutor:
    def __init__(self, response=None, error=None):
        self.response = (
            {"status": "success", "output": "compensated"}
            if response is None
            else response
        )
        self.error = error
        self.calls = []

    def execute(self, *args, **kwargs):
        self.calls.append((args, kwargs))

        if self.error is not None:
            raise self.error

        return self.response


def make_action(
    *,
    action_id="action:original-1",
    execution_id="original-1",
    plan_id="plan-1",
    step_id="step-1",
):
    return ActionIdentity(
        action_id=action_id,
        execution_id=execution_id,
        plan_id=plan_id,
        step_id=step_id,
        agent_name="test-worker",
        capability_type="file_write",
        tool_name="write_file",
        original_query="move this file",
        reversible=True,
        confirmation_required=True,
    )


def make_contract(
    action,
    *,
    mode="automatic",
    confirmation_required=True,
    inputs=None,
):
    if mode == "manual":
        return CompensationContract.manual(
            action_id=action.action_id,
            description="Restore the original file manually.",
            reason="External operation requires human review.",
            confirmation_required=confirmation_required,
        )

    return CompensationContract.automatic(
        action_id=action.action_id,
        compensation_capability_type="file_write",
        compensation_tool_name="restore_file",
        compensation_inputs=(
            {"backup_id": "backup-1"}
            if inputs is None
            else inputs
        ),
        description="Restore original file.",
        reason="Reverse the original file mutation.",
        confirmation_required=confirmation_required,
    )


def journal_entries(journal, action_id):
    return journal.history(action_id)


def phases(journal, action_id):
    return [
        entry.phase
        for entry in journal_entries(journal, action_id)
    ]


def test_manual_compensation_returns_human_action_without_execution(tmp_path):
    action = make_action()
    contract = make_contract(action, mode="manual")

    executor = FakeToolExecutor()
    journal = ActionJournal(tmp_path / "b6-test-manual.jsonl")

    coordinator = CompensationCoordinator(
        executor,
        action_journal=journal,
    )

    result = coordinator.compensate(contract, action)

    assert result["status"] == "manual_required"
    assert result["description"]
    assert executor.calls == []


def test_non_reversible_action_is_rejected():
    action = make_action(
        action_id="action:non-reversible"
    )

    contract = CompensationContract.non_reversible(
        action_id=action.action_id,
        reason="No undo is available.",
    )

    executor = FakeToolExecutor()
    coordinator = CompensationCoordinator(executor)

    result = coordinator.compensate(contract, action)

    assert result["status"] == "error"
    assert result["reason"] == "not_reversible"
    assert executor.calls == []


def test_action_identity_mismatch_is_rejected():
    action = make_action()

    contract = CompensationContract.automatic(
        action_id="action:different",
        compensation_capability_type="file_write",
        compensation_tool_name="restore_file",
        compensation_inputs={"backup_id": "b-1"},
    )

    executor = FakeToolExecutor()
    coordinator = CompensationCoordinator(executor)

    result = coordinator.compensate(contract, action)

    assert result["status"] == "error"
    assert result["reason"] == "action_identity_mismatch"
    assert executor.calls == []


def test_confirmation_required_without_handler_fails_closed():
    action = make_action()
    contract = make_contract(
        action,
        confirmation_required=True,
    )

    executor = FakeToolExecutor()
    coordinator = CompensationCoordinator(
        executor,
        confirmation_handler=None,
    )

    result = coordinator.compensate(contract, action)

    assert result["status"] == "error"
    assert result["reason"] == "compensation_confirmation_not_granted"
    assert executor.calls == []


def test_negative_contract_confirmation_blocks():
    action = make_action()
    contract = make_contract(action)

    executor = FakeToolExecutor()

    coordinator = CompensationCoordinator(
        executor,
        confirmation_handler=lambda contract, action: False,
    )

    result = coordinator.compensate(contract, action)

    assert result["status"] == "error"
    assert result["reason"] == "compensation_confirmation_not_granted"
    assert executor.calls == []


def test_confirmation_handler_exception_fails_closed():
    action = make_action()
    contract = make_contract(action)

    executor = FakeToolExecutor()

    def broken_handler(contract, action):
        raise RuntimeError("confirmation failure")

    coordinator = CompensationCoordinator(
        executor,
        confirmation_handler=broken_handler,
    )

    result = coordinator.compensate(contract, action)

    assert result["status"] == "error"
    assert result["reason"] == "compensation_confirmation_not_granted"
    assert executor.calls == []


def test_confirmation_not_required_allows_compensation():
    action = make_action()
    contract = make_contract(
        action,
        confirmation_required=False,
    )

    executor = FakeToolExecutor()
    coordinator = CompensationCoordinator(executor)

    result = coordinator.compensate(contract, action)

    assert result["status"] == "success"
    assert len(executor.calls) == 1


def test_automatic_compensation_uses_declared_tool():
    action = make_action()
    contract = make_contract(
        action,
        confirmation_required=False,
    )

    executor = FakeToolExecutor()
    coordinator = CompensationCoordinator(executor)

    coordinator.compensate(contract, action)

    args, kwargs = executor.calls[0]

    assert args[0] == "restore_file"


def test_automatic_compensation_uses_declared_capability():
    action = make_action()
    contract = make_contract(
        action,
        confirmation_required=False,
    )

    executor = FakeToolExecutor()
    coordinator = CompensationCoordinator(executor)

    coordinator.compensate(contract, action)

    _, kwargs = executor.calls[0]

    context = kwargs["execution_context"]

    assert context.capability_type == "file_write"


def test_compensation_uses_new_execution_identity():
    action = make_action(
        execution_id="original-execution"
    )

    contract = make_contract(
        action,
        confirmation_required=False,
    )

    executor = FakeToolExecutor()
    coordinator = CompensationCoordinator(executor)

    result = coordinator.compensate(contract, action)

    _, kwargs = executor.calls[0]

    context = kwargs["execution_context"]

    assert context.execution_id != action.execution_id
    assert result["compensation_action_id"] != action.action_id


def test_compensation_context_preserves_plan_identity():
    action = make_action(
        plan_id="plan-42",
        step_id="step-7",
    )

    contract = make_contract(
        action,
        confirmation_required=False,
    )

    executor = FakeToolExecutor()
    coordinator = CompensationCoordinator(executor)

    coordinator.compensate(contract, action)

    _, kwargs = executor.calls[0]
    context = kwargs["execution_context"]

    assert context.plan_id == "plan-42"
    assert context.step_id == "step-7:compensation"


def test_compensation_context_records_original_action():
    action = make_action(
        action_id="action:source-99",
    )

    contract = make_contract(
        action,
        confirmation_required=False,
    )

    executor = FakeToolExecutor()
    coordinator = CompensationCoordinator(executor)

    coordinator.compensate(contract, action)

    _, kwargs = executor.calls[0]
    context = kwargs["execution_context"]

    assert context.metadata["original_action_id"] == (
        "action:source-99"
    )
    assert context.metadata["compensation"] is True


def test_compensation_inputs_are_json_serialized():
    action = make_action()

    payload = {
        "backup_id": "b-77",
        "path": "C:/tmp/example.txt",
        "flags": ["restore", "verify"],
    }

    contract = make_contract(
        action,
        confirmation_required=False,
        inputs=payload,
    )

    executor = FakeToolExecutor()
    coordinator = CompensationCoordinator(executor)

    coordinator.compensate(contract, action)

    args, _ = executor.calls[0]

    decoded = json.loads(args[1])

    assert decoded == payload


def test_success_records_original_compensation_lifecycle(tmp_path):
    action = make_action()
    contract = make_contract(
        action,
        confirmation_required=False,
    )

    executor = FakeToolExecutor()
    journal = ActionJournal(
        tmp_path / "b6-test-success.jsonl"
    )

    coordinator = CompensationCoordinator(
        executor,
        action_journal=journal,
    )

    result = coordinator.compensate(contract, action)

    assert result["status"] == "success"
    assert phases(journal, action.action_id) == [
        "compensation_started",
        "compensation_succeeded",
    ]


def test_executor_error_result_records_compensation_failure(tmp_path):
    action = make_action()
    contract = make_contract(
        action,
        confirmation_required=False,
    )

    executor = FakeToolExecutor(
        response={
            "status": "error",
            "output": "restore rejected",
        }
    )

    journal = ActionJournal(
        tmp_path / "b6-test-error-result.jsonl"
    )

    coordinator = CompensationCoordinator(
        executor,
        action_journal=journal,
    )

    result = coordinator.compensate(contract, action)

    assert result["status"] == "error"
    assert result["reason"] == "compensation_execution_failed"

    assert phases(journal, action.action_id) == [
        "compensation_started",
        "compensation_failed",
    ]


def test_executor_exception_records_compensation_failure(tmp_path):
    action = make_action()
    contract = make_contract(
        action,
        confirmation_required=False,
    )

    executor = FakeToolExecutor(
        error=RuntimeError("restore tool crashed")
    )

    journal = ActionJournal(
        tmp_path / "b6-test-exception.jsonl"
    )

    coordinator = CompensationCoordinator(
        executor,
        action_journal=journal,
    )

    result = coordinator.compensate(contract, action)

    assert result["status"] == "error"
    assert result["reason"] == "tool_executor_exception"
    assert result["exception_type"] == "RuntimeError"

    assert phases(journal, action.action_id) == [
        "compensation_started",
        "compensation_failed",
    ]


def test_resource_policy_is_forwarded():
    action = make_action()
    contract = make_contract(
        action,
        confirmation_required=False,
    )

    executor = FakeToolExecutor()

    coordinator = CompensationCoordinator(executor)

    sentinel_policy = object()

    coordinator.compensate(
        contract,
        action,
        resource_policy=sentinel_policy,
    )

    _, kwargs = executor.calls[0]

    assert kwargs["resource_policy"] is sentinel_policy
