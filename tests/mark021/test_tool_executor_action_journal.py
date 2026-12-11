from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pytest

from core.execution.action_journal import ActionJournal
from core.execution.tool_executor import ToolExecutor


class FakePermissionManager:
    def __init__(self, allowed=True):
        self.allowed = allowed
        self.calls = []

    def validate_capability(self, agent_name, capability):
        self.calls.append((agent_name, capability))
        return self.allowed


class FakeToolRegistry:
    def __init__(self, declared_capability="file_write", response=None):
        self.declared_capability = declared_capability
        self.response = response or {
            "status": "success",
            "output": "ok",
        }
        self.calls = []

    def get_required_capability(self, tool_name):
        self.calls.append(("capability", tool_name))
        return self.declared_capability

    def execute(self, tool_name, input_data, description=""):
        self.calls.append(
            ("execute", tool_name, input_data, description)
        )
        return self.response


class FakeEnforcement:
    def __init__(self, allowed=True, reason=""):
        self.allowed = allowed
        self.reason = reason


class FakeExecutionRuntime:
    def __init__(self, allowed=True, reason=""):
        self.allowed = allowed
        self.reason = reason
        self.calls = []

    def enforce_resource_policy(self, context, policy=None):
        self.calls.append((context, policy))
        return FakeEnforcement(
            allowed=self.allowed,
            reason=self.reason,
        )


def make_context(
    *,
    execution_id="exec-001",
    plan_id="plan-001",
    step_id="step-001",
    capability_type="file_write",
):
    return SimpleNamespace(
        execution_id=execution_id,
        plan_id=plan_id,
        step_id=step_id,
        capability_type=capability_type,
        metadata={
            "agent_name": "agent_loop",
            "original_query": "create a file",
        },
    )


def get_phases(journal, action_id):
    return [
        entry.phase
        for entry in journal.history(action_id)
    ]


def test_successful_execution_is_fully_journaled():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        registry = FakeToolRegistry()
        permissions = FakePermissionManager(True)
        runtime = FakeExecutionRuntime(True)

        executor = ToolExecutor(
            registry,
            permission_manager=permissions,
            action_journal=journal,
        )

        result = executor.execute(
            "write_file",
            "secret-input",
            description="Create file",
            execution_runtime=runtime,
            execution_context=make_context(),
        )

        assert result["status"] == "success"

        assert get_phases(
            journal,
            "action:exec-001",
        ) == [
            "created",
            "authorized",
            "execution_started",
            "execution_succeeded",
        ]


def test_action_identity_uses_canonical_execution_context():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        executor = ToolExecutor(
            FakeToolRegistry(),
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
        )

        executor.execute(
            "write_file",
            "payload",
            execution_runtime=FakeExecutionRuntime(),
            execution_context=make_context(),
        )

        entry = journal.history("action:exec-001")[0]

        assert entry.data["tool_name"] == "write_file"
        assert entry.data["requested_capability"] == "file_write"
        assert entry.data["agent_name"] == "agent_loop"
        assert entry.data["plan_id"] == "plan-001"
        assert entry.data["step_id"] == "step-001"


def test_permission_denial_is_journaled_and_tool_is_not_called():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        registry = FakeToolRegistry()

        executor = ToolExecutor(
            registry,
            permission_manager=FakePermissionManager(False),
            action_journal=journal,
        )

        result = executor.execute(
            "write_file",
            "payload",
            execution_runtime=FakeExecutionRuntime(),
            execution_context=make_context(),
        )

        assert result["status"] == "error"

        assert get_phases(
            journal,
            "action:exec-001",
        ) == [
            "created",
            "cancelled",
        ]

        assert not any(
            call[0] == "execute"
            for call in registry.calls
        )


def test_missing_declared_capability_is_journaled():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        executor = ToolExecutor(
            FakeToolRegistry(declared_capability=None),
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
        )

        result = executor.execute(
            "write_file",
            "payload",
            execution_runtime=FakeExecutionRuntime(),
            execution_context=make_context(),
        )

        assert result["status"] == "error"

        assert get_phases(
            journal,
            "action:exec-001",
        ) == [
            "created",
            "cancelled",
        ]


def test_resource_policy_denial_is_journaled_after_authorization():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        executor = ToolExecutor(
            FakeToolRegistry(),
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
        )

        result = executor.execute(
            "write_file",
            "payload",
            execution_runtime=FakeExecutionRuntime(
                allowed=False,
                reason="Outside allowed workspace",
            ),
            execution_context=make_context(),
        )

        assert result["status"] == "error"

        assert get_phases(
            journal,
            "action:exec-001",
        ) == [
            "created",
            "authorized",
            "cancelled",
        ]


def test_registry_exception_is_journaled_then_re_raised():
    class RaisingRegistry(FakeToolRegistry):
        def execute(self, tool_name, input_data, description=""):
            raise RuntimeError("tool exploded")

    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        executor = ToolExecutor(
            RaisingRegistry(),
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
        )

        with pytest.raises(RuntimeError, match="tool exploded"):
            executor.execute(
                "write_file",
                "payload",
                execution_runtime=FakeExecutionRuntime(),
                execution_context=make_context(),
            )

        assert get_phases(
            journal,
            "action:exec-001",
        ) == [
            "created",
            "authorized",
            "execution_started",
            "execution_failed",
        ]


def test_input_payload_is_not_written_to_journal():
    with TemporaryDirectory() as tmp:
        journal_path = Path(tmp) / "action_journal.jsonl"
        journal = ActionJournal(journal_path)

        secret = "HIGHLY-SENSITIVE-INPUT-123"

        executor = ToolExecutor(
            FakeToolRegistry(),
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
        )

        executor.execute(
            "write_file",
            secret,
            execution_runtime=FakeExecutionRuntime(),
            execution_context=make_context(),
        )

        raw = journal_path.read_text(encoding="utf-8")

        assert secret not in raw


def test_output_payload_is_not_written_to_journal():
    with TemporaryDirectory() as tmp:
        journal_path = Path(tmp) / "action_journal.jsonl"
        journal = ActionJournal(journal_path)

        secret_output = "PRIVATE-OUTPUT-456"

        executor = ToolExecutor(
            FakeToolRegistry(
                response={
                    "status": "success",
                    "output": secret_output,
                }
            ),
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
        )

        executor.execute(
            "write_file",
            "payload",
            execution_runtime=FakeExecutionRuntime(),
            execution_context=make_context(),
        )

        raw = journal_path.read_text(encoding="utf-8")

        assert secret_output not in raw


def test_injected_journal_is_preserved():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        executor = ToolExecutor(
            FakeToolRegistry(),
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
        )

        assert executor._action_journal is journal


def test_permission_manager_contract_is_unchanged():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        permissions = FakePermissionManager(True)

        executor = ToolExecutor(
            FakeToolRegistry(),
            permission_manager=permissions,
            action_journal=journal,
        )

        result = executor.execute(
            "write_file",
            "payload",
            execution_runtime=FakeExecutionRuntime(),
            execution_context=make_context(),
        )

        assert result["status"] == "success"
        assert permissions.calls == [
            ("agent_loop", "file_write")
        ]


def test_resource_policy_receives_original_context():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        runtime = FakeExecutionRuntime(True)
        context = make_context()

        executor = ToolExecutor(
            FakeToolRegistry(),
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
        )

        executor.execute(
            "write_file",
            "payload",
            execution_runtime=runtime,
            execution_context=context,
        )

        assert runtime.calls[0][0] is context


def test_tool_registry_call_contract_is_unchanged():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        registry = FakeToolRegistry()

        executor = ToolExecutor(
            registry,
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
        )

        executor.execute(
            "write_file",
            "payload",
            description="Create a file",
            execution_runtime=FakeExecutionRuntime(),
            execution_context=make_context(),
        )

        assert registry.calls[-1] == (
            "execute",
            "write_file",
            "payload",
            "Create a file",
        )


def test_journal_failure_does_not_change_execution_behavior():
    class BrokenJournal:
        def append(self, *args, **kwargs):
            raise OSError("journal unavailable")

    registry = FakeToolRegistry()

    executor = ToolExecutor(
        registry,
        permission_manager=FakePermissionManager(True),
        action_journal=BrokenJournal(),
    )

    result = executor.execute(
        "write_file",
        "payload",
        execution_runtime=FakeExecutionRuntime(),
        execution_context=make_context(),
    )

    assert result["status"] == "success"
    assert registry.calls[-1][0] == "execute"


def test_context_without_runtime_is_rejected():
    executor = ToolExecutor(
        FakeToolRegistry(),
        permission_manager=FakePermissionManager(True),
        action_journal=ActionJournal(
            Path(
                TemporaryDirectory().name
            ) / "action_journal.jsonl"
        ),
    )

    with pytest.raises(
        ValueError,
        match="execution_runtime is required when execution_context is provided",
    ):
        executor.execute(
            "write_file",
            "payload",
            execution_context=make_context(),
        )
