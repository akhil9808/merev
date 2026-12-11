from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from core.completion.contracts import (
    CompletionContract,
    CompletionOutcome,
    VerificationResult,
)
from core.completion.verification import CompletionVerifier
from core.execution.action_contract import ActionIdentity
from core.execution.action_journal import ActionJournal
from core.execution.compensation_contract import (
    CompensationContract,
)
from core.execution.compensation_coordinator import (
    CompensationCoordinator,
)
from core.execution.post_compensation_verifier import (
    MISMATCH,
    UNABLE_TO_VERIFY,
    VERIFIED,
    PostCompensationVerifier,
)
from core.kernel.execution.execution_runtime import ExecutionContext


class FakeExecutionRuntime:
    def __init__(self):
        self.calls = []

    def enforce_resource_policy(
        self,
        execution_context,
        policy=None,
    ):
        self.calls.append(
            (execution_context, policy)
        )

        class Enforcement:
            allowed = True
            reason = ""

        return Enforcement()


class FileRestoringToolExecutor:
    def __init__(
        self,
        *,
        corrupt=False,
    ):
        self.calls = []
        self.corrupt = corrupt

    def execute(self, *args, **kwargs):
        self.calls.append(
            (args, kwargs)
        )

        payload = json.loads(args[1])

        current = Path(payload["current_path"])
        original = Path(payload["original_path"])

        original.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        if self.corrupt:
            original.write_text(
                "CORRUPTED",
                encoding="utf-8",
            )

            if current.exists():
                current.unlink()
        else:
            shutil.move(
                str(current),
                str(original),
            )

        return {
            "status": "success",
            "output": "restored",
        }


class NoOpToolExecutor:
    def __init__(self):
        self.calls = []

    def execute(self, *args, **kwargs):
        self.calls.append(
            (args, kwargs)
        )

        return {
            "status": "success",
            "output": "compensation acknowledged",
        }


class FailingToolExecutor:
    def __init__(self):
        self.calls = []

    def execute(self, *args, **kwargs):
        self.calls.append(
            (args, kwargs)
        )

        return {
            "status": "error",
            "output": "compensation failed",
        }


class RaisingToolExecutor:
    def __init__(self):
        self.calls = []

    def execute(self, *args, **kwargs):
        self.calls.append(
            (args, kwargs)
        )

        raise RuntimeError(
            "compensation tool crashed"
        )


class InconclusiveVerifier(CompletionVerifier):
    def verify(self, contract):
        return VerificationResult(
            outcome=CompletionOutcome.INCONCLUSIVE,
            verifier="test-verifier",
            method="inconclusive",
            reason="No authoritative evidence.",
            verified_at=1.0,
        )

    def verify_with_evidence(self, contract):
        result = self.verify(contract)
        return result, ()


class RaisingVerifier(CompletionVerifier):
    def verify(self, contract):
        raise RuntimeError(
            "verification unavailable"
        )

    def verify_with_evidence(self, contract):
        raise RuntimeError(
            "verification unavailable"
        )


def make_action(
    *,
    action_id="action:original",
):
    return ActionIdentity(
        action_id=action_id,
        execution_id="exec-original",
        plan_id="plan-1",
        step_id="step-1",
        agent_name="test-worker",
        capability_type="file_write",
        tool_name="write_file",
        original_query="restore file",
        reversible=True,
        confirmation_required=False,
    )


def make_compensation_contract(
    action,
    *,
    inputs=None,
):
    return CompensationContract.automatic(
        action_id=action.action_id,
        compensation_capability_type="file_write",
        compensation_tool_name="restore_file",
        compensation_inputs=(
            {
                "current_path": "placeholder-current",
                "original_path": "placeholder-original",
            }
            if inputs is None
            else inputs
        ),
        description="Restore original file.",
        confirmation_required=False,
    )


def make_verification_contract(
    original_path: Path,
    destination_path: Path,
    digest: str,
):
    return CompletionContract(
        objective="Restore file to original state.",
        success_criteria=(
            f"exists:{original_path}",
            f"absent:{destination_path}",
            f"sha256:{original_path}={digest}",
        ),
        verification_methods=(
            "filesystem-existence",
            "filesystem-absence",
            "filesystem-sha256",
        ),
        evidence_requirements=(
            "filesystem-observation",
        ),
    )


def phases(journal, action_id):
    return [
        entry.phase
        for entry in journal.history(action_id)
    ]


def test_filesystem_verifier_can_prove_restored_state(tmp_path):
    original = tmp_path / "original.txt"
    destination = tmp_path / "destination.txt"

    original.write_text(
        "canonical content",
        encoding="utf-8",
    )

    digest = hashlib.sha256(
        original.read_bytes()
    ).hexdigest()

    shutil.move(
        str(original),
        str(destination),
    )

    contract = make_verification_contract(
        original,
        destination,
        digest,
    )

    verifier = PostCompensationVerifier()

    shutil.move(
        str(destination),
        str(original),
    )

    result = verifier.verify(contract)

    assert result.outcome == VERIFIED
    assert all(result.criterion_results)
    assert len(result.evidence) == 3


def test_b7_requires_verification_contract_before_execution():
    action = make_action()
    contract = make_compensation_contract(action)

    executor = NoOpToolExecutor()
    coordinator = CompensationCoordinator(executor)

    result = coordinator.compensate_and_verify(
        contract,
        action,
        execution_runtime=FakeExecutionRuntime(),
    )

    assert result["status"] == "error"
    assert result["reason"] == (
        "verification_contract_required"
    )
    assert executor.calls == []


def test_verified_compensation_requires_real_restored_state(
    tmp_path,
):
    original = tmp_path / "original.txt"
    destination = tmp_path / "destination.txt"

    original.write_text(
        "canonical content",
        encoding="utf-8",
    )

    digest = hashlib.sha256(
        original.read_bytes()
    ).hexdigest()

    shutil.move(
        str(original),
        str(destination),
    )

    action = make_action()

    compensation = make_compensation_contract(
        action,
        inputs={
            "current_path": str(destination),
            "original_path": str(original),
        },
    )

    verification_contract = make_verification_contract(
        original,
        destination,
        digest,
    )

    executor = FileRestoringToolExecutor()

    journal = ActionJournal(
        tmp_path / "journal.jsonl"
    )

    coordinator = CompensationCoordinator(
        executor,
        action_journal=journal,
    )

    result = coordinator.compensate_and_verify(
        compensation,
        action,
        execution_runtime=FakeExecutionRuntime(),
        verification_contract=verification_contract,
    )

    assert result["status"] == "success"
    assert result["verification_status"] == VERIFIED
    assert result["verification"]["outcome"] == VERIFIED
    assert original.exists()
    assert not destination.exists()

    assert phases(
        journal,
        action.action_id,
    ) == [
        "compensation_started",
        "compensation_succeeded",
        "verification_succeeded",
    ]


def test_hash_mismatch_is_not_treated_as_verified(
    tmp_path,
):
    original = tmp_path / "original.txt"
    destination = tmp_path / "destination.txt"

    original.write_text(
        "canonical content",
        encoding="utf-8",
    )

    digest = hashlib.sha256(
        original.read_bytes()
    ).hexdigest()

    shutil.move(
        str(original),
        str(destination),
    )

    action = make_action(
        action_id="action:hash-mismatch",
    )

    compensation = make_compensation_contract(
        action,
        inputs={
            "current_path": str(destination),
            "original_path": str(original),
        },
    )

    verification_contract = make_verification_contract(
        original,
        destination,
        digest,
    )

    executor = FileRestoringToolExecutor(
        corrupt=True,
    )

    journal = ActionJournal(
        tmp_path / "journal.jsonl"
    )

    coordinator = CompensationCoordinator(
        executor,
        action_journal=journal,
    )

    result = coordinator.compensate_and_verify(
        compensation,
        action,
        execution_runtime=FakeExecutionRuntime(),
        verification_contract=verification_contract,
    )

    assert result["status"] == "error"
    assert result["reason"] == (
        "compensation_verification_mismatch"
    )
    assert result["verification_status"] == MISMATCH

    assert phases(
        journal,
        action.action_id,
    ) == [
        "compensation_started",
        "compensation_succeeded",
        "verification_failed",
    ]


def test_corrupted_original_causes_mismatch(
    tmp_path,
):
    original = tmp_path / "original.txt"
    destination = tmp_path / "destination.txt"

    original.write_text(
        "canonical content",
        encoding="utf-8",
    )

    digest = hashlib.sha256(
        original.read_bytes()
    ).hexdigest()

    action = make_action(
        action_id="action:corrupted-original",
    )

    compensation = make_compensation_contract(
        action,
    )

    verification_contract = make_verification_contract(
        original,
        destination,
        digest,
    )

    original.write_text(
        "corrupted content",
        encoding="utf-8",
    )

    executor = NoOpToolExecutor()

    journal = ActionJournal(
        tmp_path / "journal.jsonl"
    )

    coordinator = CompensationCoordinator(
        executor,
        action_journal=journal,
    )

    result = coordinator.compensate_and_verify(
        compensation,
        action,
        execution_runtime=FakeExecutionRuntime(),
        verification_contract=verification_contract,
    )

    assert result["status"] == "error"
    assert result["verification_status"] == "MISMATCH"
    assert (
        result.get("error") == "compensation_verification_mismatch"
        or result.get("reason") == "compensation_verification_mismatch"
    )
def test_inconclusive_verification_fails_closed(
    tmp_path,
):
    action = make_action(
        action_id="action:inconclusive",
    )

    compensation = make_compensation_contract(
        action,
    )

    coordinator = CompensationCoordinator(
        NoOpToolExecutor(),
        action_journal=ActionJournal(
            tmp_path / "journal.jsonl"
        ),
    )

    verification_contract = CompletionContract(
        objective="Unknown restoration state.",
        success_criteria=(
            "unsupported:state",
        ),
    )

    result = coordinator.compensate_and_verify(
        compensation,
        action,
        execution_runtime=FakeExecutionRuntime(),
        verification_contract=verification_contract,
    )

    assert result["status"] == "error"
    assert result["verification_status"] == UNABLE_TO_VERIFY


def test_injected_inconclusive_verifier_is_mapped(
    tmp_path,
):
    action = make_action(
        action_id="action:injected-inconclusive",
    )

    compensation = make_compensation_contract(
        action,
    )

    coordinator = CompensationCoordinator(
        NoOpToolExecutor(),
        action_journal=ActionJournal(
            tmp_path / "journal.jsonl"
        ),
    )

    verification_contract = CompletionContract(
        objective="Restored state.",
        success_criteria=(
            "exists:placeholder",
        ),
    )

    result = coordinator.compensate_and_verify(
        compensation,
        action,
        execution_runtime=FakeExecutionRuntime(),
        verification_contract=verification_contract,
        verifier=PostCompensationVerifier(
            InconclusiveVerifier()
        ),
    )

    assert result["status"] == "error"
    assert result["verification_status"] == UNABLE_TO_VERIFY
    assert result["reason"] == (
        "compensation_verification_unavailable"
    )


def test_verifier_exception_fails_closed(
    tmp_path,
):
    action = make_action(
        action_id="action:verifier-exception",
    )

    compensation = make_compensation_contract(
        action,
    )

    coordinator = CompensationCoordinator(
        NoOpToolExecutor(),
        action_journal=ActionJournal(
            tmp_path / "journal.jsonl"
        ),
    )

    verification_contract = CompletionContract(
        objective="Restored state.",
        success_criteria=(
            "exists:placeholder",
        ),
    )

    result = coordinator.compensate_and_verify(
        compensation,
        action,
        execution_runtime=FakeExecutionRuntime(),
        verification_contract=verification_contract,
        verifier=PostCompensationVerifier(
            RaisingVerifier()
        ),
    )

    assert result["status"] == "error"
    assert result["verification_status"] == UNABLE_TO_VERIFY
    assert result["reason"] == (
        "compensation_verification_unavailable"
    )
    assert result["exception_type"] == (
        "RuntimeError"
    )


def test_compensation_execution_error_prevents_verification(
    tmp_path,
):
    action = make_action(
        action_id="action:execution-error",
    )

    compensation = make_compensation_contract(
        action,
    )

    coordinator = CompensationCoordinator(
        FailingToolExecutor(),
        action_journal=ActionJournal(
            tmp_path / "journal.jsonl"
        ),
    )

    verification_contract = CompletionContract(
        objective="Restored state.",
        success_criteria=(
            "exists:placeholder",
        ),
    )

    result = coordinator.compensate_and_verify(
        compensation,
        action,
        execution_runtime=FakeExecutionRuntime(),
        verification_contract=verification_contract,
    )

    assert result["status"] == "error"
    assert result["verification_status"] == UNABLE_TO_VERIFY
    assert result["verification_reason"] == (
        "Compensation execution did not succeed."
    )


def test_compensation_execution_exception_prevents_verification(
    tmp_path,
):
    action = make_action(
        action_id="action:execution-exception",
    )

    compensation = make_compensation_contract(
        action,
    )

    coordinator = CompensationCoordinator(
        RaisingToolExecutor(),
        action_journal=ActionJournal(
            tmp_path / "journal.jsonl"
        ),
    )

    verification_contract = CompletionContract(
        objective="Restored state.",
        success_criteria=(
            "exists:placeholder",
        ),
    )

    result = coordinator.compensate_and_verify(
        compensation,
        action,
        execution_runtime=FakeExecutionRuntime(),
        verification_contract=verification_contract,
    )

    assert result["status"] == "error"
    assert result["verification_status"] == UNABLE_TO_VERIFY
    assert result["verification_reason"] == (
        "Compensation execution did not succeed."
    )


def test_resource_policy_is_forwarded_through_verified_path(
    tmp_path,
):
    action = make_action(
        action_id="action:resource-policy",
    )

    compensation = make_compensation_contract(
        action,
    )

    sentinel_policy = object()

    executor = NoOpToolExecutor()

    coordinator = CompensationCoordinator(
        executor,
        action_journal=ActionJournal(
            tmp_path / "journal.jsonl"
        ),
    )

    verification_contract = CompletionContract(
        objective="Restored state.",
        success_criteria=(
            "unsupported:state",
        ),
    )

    coordinator.compensate_and_verify(
        compensation,
        action,
        execution_runtime=FakeExecutionRuntime(),
        resource_policy=sentinel_policy,
        verification_contract=verification_contract,
    )

    _, kwargs = executor.calls[0]

    assert kwargs["resource_policy"] is sentinel_policy
    assert kwargs["execution_context"].metadata[
        "original_action_id"
    ] == action.action_id


def test_verified_path_uses_new_compensation_context(
    tmp_path,
):
    action = make_action(
        action_id="action:new-context",
    )

    compensation = make_compensation_contract(
        action,
    )

    executor = NoOpToolExecutor()

    coordinator = CompensationCoordinator(
        executor,
        action_journal=ActionJournal(
            tmp_path / "journal.jsonl"
        ),
    )

    verification_contract = CompletionContract(
        objective="Restored state.",
        success_criteria=(
            "unsupported:state",
        ),
    )

    coordinator.compensate_and_verify(
        compensation,
        action,
        execution_runtime=FakeExecutionRuntime(),
        verification_contract=verification_contract,
    )

    _, kwargs = executor.calls[0]

    context = kwargs["execution_context"]

    assert context.execution_id != action.execution_id
    assert context.plan_id == action.plan_id
    assert context.step_id == "step-1:compensation"
    assert context.capability_type == "file_write"


def test_original_action_journal_records_verification_failure(
    tmp_path,
):
    action = make_action(
        action_id="action:journal-failure",
    )

    compensation = make_compensation_contract(
        action,
    )

    journal = ActionJournal(
        tmp_path / "journal.jsonl"
    )

    coordinator = CompensationCoordinator(
        NoOpToolExecutor(),
        action_journal=journal,
    )

    verification_contract = CompletionContract(
        objective="Restored state.",
        success_criteria=(
            "unsupported:state",
        ),
    )

    coordinator.compensate_and_verify(
        compensation,
        action,
        execution_runtime=FakeExecutionRuntime(),
        verification_contract=verification_contract,
    )

    entries = journal.history(
        action.action_id
    )

    assert entries[-1].phase == (
        "verification_failed"
    )
    assert entries[-1].data[
        "verification_status"
    ] == UNABLE_TO_VERIFY


def test_b7_verifier_does_not_mutate_target_state(
    tmp_path,
):
    target = tmp_path / "target.txt"

    target.write_text(
        "immutable",
        encoding="utf-8",
    )

    digest_before = hashlib.sha256(
        target.read_bytes()
    ).hexdigest()

    contract = CompletionContract(
        objective="Observe existing target.",
        success_criteria=(
            f"exists:{target}",
            f"sha256:{target}={digest_before}",
        ),
    )

    verifier = PostCompensationVerifier()

    result = verifier.verify(contract)

    digest_after = hashlib.sha256(
        target.read_bytes()
    ).hexdigest()

    assert result.outcome == VERIFIED
    assert digest_after == digest_before
    assert target.read_text(
        encoding="utf-8"
    ) == "immutable"