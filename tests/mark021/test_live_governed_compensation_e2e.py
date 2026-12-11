from __future__ import annotations

import hashlib
import json
from pathlib import Path

from core.completion.contracts import CompletionContract
from core.execution.action_contract import ActionIdentity
from core.execution.compensation_contract import CompensationContract
from core.kernel.bootstrap.service_registration import register_services
from core.kernel.service_container import ServiceContainer
from core.kernel.execution.execution_runtime import ExecutionContext
from core.execution.post_compensation_verifier import (
    VERIFIED,
    PostCompensationVerifier,
)


TOOL_NAME = "aifiles_file_write"
CAPABILITY = "file_write"
AGENT = "agent_loop"
PLAN_ID = "mark021-live-e2e"
STEP_ID = "real-file-mutation"


def _fixture_root() -> Path:
    root = (
        Path(__file__).resolve().parents[2]
        / ".mark021-live-e2e-fixture"
    )
    root.mkdir(parents=True, exist_ok=True)
    return root


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_journal_phases(journal, action_id: str) -> list[str]:
    return [
        entry.phase
        for entry in journal.history(action_id)
    ]


def test_real_governed_compensation_e2e():
    root = _fixture_root()
    target = root / "governed_compensation.txt"

    original_content = "MARK-021 ORIGINAL STATE\n"
    mutated_content = "MARK-021 MUTATED STATE\n"

    target.write_bytes(
        original_content.encode("utf-8"),
    )

    original_digest = _sha256(target)

    container = ServiceContainer()
    register_services(container)

    tool_registry = container.get("tool_registry")
    permission_manager = container.get("permission_manager")
    tool_executor = container.get("tool_executor")
    action_journal = container.get("action_journal")
    compensation_coordinator = container.get(
        "compensation_coordinator"
    )
    post_verifier = container.get(
        "post_compensation_verifier"
    )
    execution_runtime = container.get(
        "execution_runtime"
    )

    assert tool_registry.has_tool(TOOL_NAME)
    assert (
        tool_registry.get_required_capability(TOOL_NAME)
        == CAPABILITY
    )
    assert permission_manager.validate_capability(
        AGENT,
        CAPABILITY,
    ) is True

    assert tool_executor._action_journal is action_journal
    assert (
        tool_executor._confirmation_policy
        is container.get("confirmation_policy")
    )
    assert (
        compensation_coordinator._tool_executor
        is tool_executor
    )
    assert compensation_coordinator.action_journal is action_journal
    assert isinstance(
        post_verifier,
        PostCompensationVerifier,
    )

    original_context = ExecutionContext(
        execution_id="mark021-original-execution",
        plan_id=PLAN_ID,
        step_id=STEP_ID,
        capability_type=CAPABILITY,
        inputs={
            "path": str(target),
            "content": mutated_content,
            "operation": "write",
        },
        metadata={
            "agent_name": AGENT,
            "worker_name": AGENT,
            "original_query": (
                "Mutate the isolated MARK-021 fixture file."
            ),
            "reversible": True,
            "confirmation_required": False,
        },
    )

    assert execution_runtime.register_context(
        original_context
    ) is True

    original_execution = tool_executor.execute(
        TOOL_NAME,
        json.dumps(
            {
                "operation": "write",
                "path": str(target),
                "content": mutated_content,
            }
        ),
        description="MARK-021 live governed mutation",
        execution_runtime=execution_runtime,
        execution_context=original_context,
    )

    assert original_execution["status"] == "success"
    assert target.read_text(encoding="utf-8") == mutated_content
    assert _sha256(target) != original_digest

    # The raw ExecutionContext intentionally does not carry the selected
    # tool name. ToolExecutor is the canonical seam that combines the
    # execution context with the selected provider tool.
    action = tool_executor._build_action_identity(
        original_context,
        TOOL_NAME,
    )

    assert action.execution_id == original_context.execution_id
    assert action.plan_id == PLAN_ID
    assert action.step_id == STEP_ID
    assert action.agent_name == AGENT
    assert action.capability_type == CAPABILITY
    assert action.tool_name == TOOL_NAME
    assert action.reversible is True
    assert action.confirmation_required is False

    compensation = CompensationContract.automatic(
        action_id=action.action_id,
        compensation_capability_type=CAPABILITY,
        compensation_tool_name=TOOL_NAME,
        compensation_inputs={
            "operation": "write",
            "path": str(target),
            "content": original_content,
        },
        description=(
            "Restore the isolated fixture to its original state."
        ),
        reason=(
            "MARK-021 real governed compensation E2E."
        ),
        confirmation_required=False,
    )

    verification_contract = CompletionContract(
        objective="Restore original MARK-021 fixture state.",
        success_criteria=(
            f"exists:{target}",
            f"sha256:{target}={original_digest}",
        ),
    )

    result = compensation_coordinator.compensate_and_verify(
        compensation,
        action,
        execution_runtime=execution_runtime,
        verification_contract=verification_contract,
        verifier=post_verifier,
    )

    assert result["status"] == "success", result
    assert result["verification_status"] == VERIFIED, result
    assert target.exists()
    assert target.read_text(encoding="utf-8") == original_content
    assert _sha256(target) == original_digest

    original_phases = _read_journal_phases(
        action_journal,
        action.action_id,
    )

    assert "created" in original_phases
    assert "authorized" in original_phases
    assert "execution_started" in original_phases
    assert "execution_succeeded" in original_phases
    assert "compensation_started" in original_phases
    assert "verification_succeeded" in original_phases

    compensation_execution_id = (
        result.get("execution_id")
        or result.get("compensation_execution_id")
        or result.get("compensation", {}).get(
            "execution_id"
        )
    )

    if compensation_execution_id:
        assert (
            compensation_execution_id
            != original_context.execution_id
        )

    print("")
    print("=" * 60)
    print("MARK-021 REAL GOVERNED COMPENSATION E2E: PASS")
    print("=" * 60)
    print("tool                  :", TOOL_NAME)
    print("capability             :", CAPABILITY)
    print("original execution     :", original_context.execution_id)
    print("action id              :", action.action_id)
    print("original sha256        :", original_digest)
    print(
        "final sha256           :",
        _sha256(target),
    )
    print(
        "verification status    :",
        result["verification_status"],
    )
    print(
        "journal phases         :",
        " -> ".join(original_phases),
    )
    print("=" * 60)

    target.unlink(missing_ok=True)
    try:
        root.rmdir()
    except OSError:
        pass


