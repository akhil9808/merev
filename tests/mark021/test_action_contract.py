from types import SimpleNamespace

from core.execution.action_contract import (
    ACTION_CONTRACT_VERSION,
    ActionIdentity,
)


def test_contract_version_is_defined():
    assert ACTION_CONTRACT_VERSION == "MARK-021-B0.1"


def test_identity_uses_existing_execution_context():
    context = SimpleNamespace(
        execution_id="exec-001",
        plan_id="plan-001",
        step_id="step-001",
        capability_type="file_read",
        metadata={
            "agent_name": "agent_loop",
            "tool_name": "file_tool",
            "original_query": "Find my resume",
            "reversible": False,
            "confirmation_required": False,
        },
    )

    identity = ActionIdentity.from_execution_context(context)

    assert identity.action_id == "action:exec-001"
    assert identity.execution_id == "exec-001"
    assert identity.plan_id == "plan-001"
    assert identity.step_id == "step-001"
    assert identity.agent_name == "agent_loop"
    assert identity.capability_type == "file_read"
    assert identity.tool_name == "file_tool"
    assert identity.original_query == "Find my resume"
    assert identity.reversible is False
    assert identity.confirmation_required is False


def test_worker_name_compatibility():
    context = SimpleNamespace(
        execution_id="exec-002",
        plan_id=None,
        step_id=None,
        capability_type="browser_control",
        metadata={
            "worker_name": "browser_agent",
        },
    )

    identity = ActionIdentity.from_execution_context(context)

    assert identity.agent_name == "browser_agent"
    assert identity.capability_type == "browser_control"


def test_action_id_is_stable():
    context = SimpleNamespace(
        execution_id="exec-stable",
        plan_id=None,
        step_id=None,
        capability_type="research",
        metadata={},
    )

    first = ActionIdentity.from_execution_context(context)
    second = ActionIdentity.from_execution_context(context)

    assert first.action_id == second.action_id
    assert first.action_id == "action:exec-stable"


def test_missing_execution_id_gets_unique_identity():
    context = SimpleNamespace(
        execution_id=None,
        plan_id=None,
        step_id=None,
        capability_type="research",
        metadata={},
    )

    first = ActionIdentity.from_execution_context(context)
    second = ActionIdentity.from_execution_context(context)

    assert first.action_id.startswith("action:")
    assert second.action_id.startswith("action:")
    assert first.action_id != second.action_id


def test_missing_authority_fields_are_not_invented():
    context = SimpleNamespace(
        execution_id="exec-003",
        plan_id=None,
        step_id=None,
        capability_type=None,
        metadata={},
    )

    identity = ActionIdentity.from_execution_context(context)

    assert identity.agent_name == ""
    assert identity.capability_type == ""


def test_metadata_round_trip():
    context = SimpleNamespace(
        execution_id="exec-004",
        plan_id="plan-004",
        step_id="step-004",
        capability_type="tool_execute",
        metadata={
            "agent_name": "agent_loop",
            "tool_name": "desktop_control",
            "original_query": "Open Downloads",
        },
    )

    identity = ActionIdentity.from_execution_context(context)

    metadata = identity.to_metadata(
        {"unrelated": "preserve-me"}
    )

    assert metadata["unrelated"] == "preserve-me"
    assert metadata["action_id"] == "action:exec-004"
    assert metadata["agent_name"] == "agent_loop"
    assert metadata["capability_type"] == "tool_execute"
    assert metadata["tool_name"] == "desktop_control"
    assert metadata["original_query"] == "Open Downloads"
    assert metadata["action_contract_version"] == "MARK-021-B0.1"


def test_serializable_dictionary():
    context = SimpleNamespace(
        execution_id="exec-005",
        plan_id="plan-005",
        step_id="step-005",
        capability_type="browser_control",
        metadata={
            "agent_name": "agent_loop",
            "tool_name": "browser",
        },
    )

    identity = ActionIdentity.from_execution_context(context)
    payload = identity.as_dict()

    assert payload["action_contract_version"] == "MARK-021-B0.1"
    assert payload["action_id"] == "action:exec-005"
    assert payload["execution_id"] == "exec-005"
    assert payload["plan_id"] == "plan-005"
    assert payload["step_id"] == "step-005"
    assert payload["agent_name"] == "agent_loop"
    assert payload["capability_type"] == "browser_control"
    assert payload["tool_name"] == "browser"
