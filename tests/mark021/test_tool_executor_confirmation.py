from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pytest

from core.execution.action_journal import ActionJournal
from core.execution.confirmation_policy import ConfirmationPolicy
from core.execution.tool_executor import ToolExecutor


class FakePermissionManager:
    def __init__(self, allowed=True):
        self.allowed = allowed
        self.calls = []

    def validate_capability(self, agent_name, capability):
        self.calls.append((agent_name, capability))
        return self.allowed


class FakeToolRegistry:
    def __init__(self, declared_capability="file_write"):
        self.declared_capability = declared_capability
        self.calls = []

    def get_required_capability(self, tool_name):
        self.calls.append(("capability", tool_name))
        return self.declared_capability

    def execute(self, tool_name, input_data, description=""):
        self.calls.append(
            ("execute", tool_name, input_data, description)
        )
        return {
            "status": "success",
            "output": "ok",
        }


class FakeExecutionRuntime:
    def __init__(self, allowed=True, reason=""):
        self.allowed = allowed
        self.reason = reason
        self.calls = []

    def enforce_resource_policy(self, context, policy=None):
        self.calls.append((context, policy))
        return SimpleNamespace(
            allowed=self.allowed,
            reason=self.reason,
        )


class BrokenConfirmationPolicy:
    def evaluate(self, action):
        raise RuntimeError("policy exploded")


def make_context(
    *,
    execution_id="exec-001",
    plan_id="plan-001",
    step_id="step-001",
    capability_type="file_write",
    reversible=None,
    confirmation_required=None,
):
    metadata = {
        "agent_name": "agent_loop",
        "original_query": "perform action",
    }

    if reversible is not None:
        metadata["reversible"] = reversible

    if confirmation_required is not None:
        metadata["confirmation_required"] = confirmation_required

    return SimpleNamespace(
        execution_id=execution_id,
        plan_id=plan_id,
        step_id=step_id,
        capability_type=capability_type,
        metadata=metadata,
    )


def phases(journal):
    return [
        entry.phase
        for entry in journal.history("action:exec-001")
    ]


def test_normal_reversible_unspecified_action_proceeds():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )
        registry = FakeToolRegistry("file_write")

        executor = ToolExecutor(
            registry,
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
        )

        result = executor.execute(
            "write_file",
            "payload",
            execution_context=make_context(),
            execution_runtime=FakeExecutionRuntime(True),
        )

        assert result["status"] == "success"
        assert phases(journal) == [
            "created",
            "authorized",
            "execution_started",
            "execution_succeeded",
        ]


def test_messaging_without_handler_is_blocked():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        registry = FakeToolRegistry("messaging")

        executor = ToolExecutor(
            registry,
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
        )

        result = executor.execute(
            "send_message",
            "payload",
            execution_context=make_context(
                capability_type="messaging",
            ),
        execution_runtime=FakeExecutionRuntime(),
        )

        assert result["status"] == "error"
        assert "[CONFIRMATION REQUIRED]" in result["output"]

        assert phases(journal) == [
            "created",
            "authorized",
            "confirmation_required",
            "cancelled",
        ]

        assert not any(
            call[0] == "execute"
            for call in registry.calls
        )


def test_messaging_with_positive_confirmation_proceeds():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        registry = FakeToolRegistry("messaging")
        received = []

        def handler(action, decision):
            received.append(
                (
                    action.action_id,
                    action.capability_type,
                    decision.decision,
                )
            )
            return True

        executor = ToolExecutor(
            registry,
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
            confirmation_handler=handler,
        )

        result = executor.execute(
            "send_message",
            "payload",
            execution_context=make_context(
                capability_type="messaging",
            ),
        execution_runtime=FakeExecutionRuntime(),
        )

        assert result["status"] == "success"
        assert received == [
            (
                "action:exec-001",
                "messaging",
                "confirm",
            )
        ]

        assert phases(journal) == [
            "created",
            "authorized",
            "confirmation_required",
            "confirmed",
            "execution_started",
            "execution_succeeded",
        ]


def test_messaging_with_negative_confirmation_is_blocked():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )
        registry = FakeToolRegistry("messaging")

        executor = ToolExecutor(
            registry,
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
            confirmation_handler=lambda action, decision: False,
        )

        result = executor.execute(
            "send_message",
            "payload",
            execution_context=make_context(
                capability_type="messaging",
            ),
        execution_runtime=FakeExecutionRuntime(),
        )

        assert result["status"] == "error"

        assert phases(journal) == [
            "created",
            "authorized",
            "confirmation_required",
            "cancelled",
        ]

        assert not any(
            call[0] == "execute"
            for call in registry.calls
        )


def test_high_risk_patch_apply_is_never_auto():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )
        registry = FakeToolRegistry("patch_apply")
        called = []

        def handler(action, decision):
            called.append(True)
            return True

        executor = ToolExecutor(
            registry,
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
            confirmation_handler=handler,
        )

        result = executor.execute(
            "patch",
            "payload",
            execution_context=make_context(
                capability_type="patch_apply",
            ),
        execution_runtime=FakeExecutionRuntime(),
        )

        assert result["status"] == "error"
        assert called == []

        assert phases(journal) == [
            "created",
            "authorized",
            "confirmation_required",
            "cancelled",
        ]


def test_high_risk_file_delete_is_never_auto():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )
        registry = FakeToolRegistry("file_delete")

        executor = ToolExecutor(
            registry,
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
            confirmation_handler=lambda action, decision: True,
        )

        result = executor.execute(
            "delete_file",
            "payload",
            execution_context=make_context(
                capability_type="file_delete",
            ),
        execution_runtime=FakeExecutionRuntime(),
        )

        assert result["status"] == "error"
        assert not any(
            call[0] == "execute"
            for call in registry.calls
        )


def test_explicit_confirmation_false_does_not_bypass_high_risk():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        executor = ToolExecutor(
            FakeToolRegistry("patch_apply"),
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
            confirmation_handler=lambda action, decision: True,
        )

        result = executor.execute(
            "patch",
            "payload",
            execution_context=make_context(
                capability_type="patch_apply",
                confirmation_required=False,
            ),
        execution_runtime=FakeExecutionRuntime(),
        )

        assert result["status"] == "error"


def test_provider_declared_capability_drives_confirmation_policy():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        executor = ToolExecutor(
            FakeToolRegistry("messaging"),
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
        )

        result = executor.execute(
            "send_message",
            "payload",
            execution_context=make_context(
                capability_type="generic_execution",
            ),
        execution_runtime=FakeExecutionRuntime(),
        )

        assert result["status"] == "error"

        latest = journal.history("action:exec-001")[-2]
        assert latest.phase == "confirmation_required"
        assert latest.data["risk_class"] == "elevated"


def test_permission_denial_prevents_confirmation_request():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )
        registry = FakeToolRegistry("messaging")
        calls = []

        def handler(action, decision):
            calls.append(True)
            return True

        executor = ToolExecutor(
            registry,
            permission_manager=FakePermissionManager(False),
            action_journal=journal,
            confirmation_handler=handler,
        )

        result = executor.execute(
            "send_message",
            "payload",
            execution_context=make_context(
                capability_type="messaging",
            ),
        execution_runtime=FakeExecutionRuntime(),
        )

        assert result["status"] == "error"
        assert calls == []

        assert phases(journal) == [
            "created",
            "cancelled",
        ]


def test_resource_policy_runs_after_confirmation():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        executor = ToolExecutor(
            FakeToolRegistry("messaging"),
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
            confirmation_handler=lambda action, decision: True,
        )

        result = executor.execute(
            "send_message",
            "payload",
            execution_context=make_context(
                capability_type="messaging",
            ),
            execution_runtime=FakeExecutionRuntime(
                allowed=False,
                reason="Not permitted by workspace policy",
            ),
        )

        assert result["status"] == "error"

        assert phases(journal) == [
            "created",
            "authorized",
            "confirmation_required",
            "confirmed",
            "cancelled",
        ]


def test_confirmation_handler_exception_fails_closed():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        def broken_handler(action, decision):
            raise RuntimeError("UI failed")

        executor = ToolExecutor(
            FakeToolRegistry("messaging"),
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
            confirmation_handler=broken_handler,
        )

        result = executor.execute(
            "send_message",
            "payload",
            execution_context=make_context(
                capability_type="messaging",
            ),
        execution_runtime=FakeExecutionRuntime(),
        )

        assert result["status"] == "error"
        assert phases(journal) == [
            "created",
            "authorized",
            "confirmation_required",
            "cancelled",
        ]


def test_confirmation_policy_error_fails_closed():
    with TemporaryDirectory() as tmp:
        journal = ActionJournal(
            Path(tmp) / "action_journal.jsonl"
        )

        executor = ToolExecutor(
            FakeToolRegistry("file_write"),
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
            confirmation_policy=BrokenConfirmationPolicy(),
        )

        result = executor.execute(
            "write_file",
            "payload",
            execution_context=make_context(),
        execution_runtime=FakeExecutionRuntime(),
        )

        assert result["status"] == "error"
        assert "[CONFIRMATION BLOCKED]" in result["output"]

        assert phases(journal) == [
            "created",
            "authorized",
            "confirmation_required",
            "cancelled",
        ]


def test_injected_confirmation_policy_is_preserved():
    policy = ConfirmationPolicy()

    executor = ToolExecutor(
        FakeToolRegistry(),
        permission_manager=FakePermissionManager(True),
        confirmation_policy=policy,
    )

    assert executor._confirmation_policy is policy


def test_default_confirmation_policy_is_created():
    executor = ToolExecutor(
        FakeToolRegistry(),
        permission_manager=FakePermissionManager(True),
    )

    assert isinstance(
        executor._confirmation_policy,
        ConfirmationPolicy,
    )


def test_confirmation_does_not_copy_input_payload_to_journal():
    with TemporaryDirectory() as tmp:
        journal_path = Path(tmp) / "action_journal.jsonl"
        journal = ActionJournal(journal_path)

        secret = "PRIVATE-MESSAGE-SECRET"

        executor = ToolExecutor(
            FakeToolRegistry("messaging"),
            permission_manager=FakePermissionManager(True),
            action_journal=journal,
            confirmation_handler=lambda action, decision: True,
        )

        executor.execute(
            "send_message",
            secret,
            execution_context=make_context(
                capability_type="messaging",
            ),
        execution_runtime=FakeExecutionRuntime(),
        )

        raw = journal_path.read_text(encoding="utf-8")

        assert secret not in raw


def test_confirmation_policy_does_not_execute_tools():
    class PolicyThatRecordsOnly:
        def __init__(self):
            self.calls = []

        def evaluate(self, action):
            self.calls.append(action)
            return SimpleNamespace(
                decision="proceed",
                risk_class="normal",
                reason="test",
                policy_version="test",
            )

    with TemporaryDirectory() as tmp:
        policy = PolicyThatRecordsOnly()
        registry = FakeToolRegistry("file_write")

        executor = ToolExecutor(
            registry,
            permission_manager=FakePermissionManager(True),
            action_journal=ActionJournal(
                Path(tmp) / "action_journal.jsonl"
            ),
            confirmation_policy=policy,
        )

        result = executor.execute(
            "write_file",
            "payload",
            execution_context=make_context(),
        execution_runtime=FakeExecutionRuntime(),
        )

        assert result["status"] == "success"
        assert len(policy.calls) == 1