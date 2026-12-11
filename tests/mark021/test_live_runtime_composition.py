from core.kernel.service_container import ServiceContainer
from core.kernel.bootstrap.service_registration import register_services

from core.execution.action_journal import ActionJournal
from core.execution.confirmation_policy import ConfirmationPolicy
from core.execution.compensation_coordinator import CompensationCoordinator
from core.execution.post_compensation_verifier import PostCompensationVerifier
from core.execution.tool_executor import ToolExecutor


def test_live_register_services_builds_mark021_services():
    container = ServiceContainer()

    result = register_services(container)

    assert result is container

    action_journal = container.get("action_journal")
    confirmation_policy = container.get("confirmation_policy")
    tool_executor = container.get("tool_executor")
    compensation_coordinator = container.get("compensation_coordinator")
    post_compensation_verifier = container.get(
        "post_compensation_verifier"
    )

    assert isinstance(action_journal, ActionJournal)
    assert isinstance(confirmation_policy, ConfirmationPolicy)
    assert isinstance(tool_executor, ToolExecutor)
    assert isinstance(
        compensation_coordinator,
        CompensationCoordinator,
    )
    assert isinstance(
        post_compensation_verifier,
        PostCompensationVerifier,
    )


def test_live_tool_executor_uses_composition_owned_governance():
    container = ServiceContainer()
    register_services(container)

    tool_executor = container.get("tool_executor")
    action_journal = container.get("action_journal")
    confirmation_policy = container.get("confirmation_policy")

    assert tool_executor._action_journal is action_journal
    assert tool_executor._confirmation_policy is confirmation_policy


def test_live_compensation_coordinator_uses_canonical_dependencies():
    container = ServiceContainer()
    register_services(container)

    compensation_coordinator = container.get(
        "compensation_coordinator"
    )
    tool_executor = container.get("tool_executor")
    action_journal = container.get("action_journal")

    assert compensation_coordinator._tool_executor is tool_executor
    assert compensation_coordinator.action_journal is action_journal


def test_live_runtime_dispatcher_uses_canonical_tool_executor():
    container = ServiceContainer()
    register_services(container)

    runtime_dispatcher = container.get("runtime_dispatcher")
    tool_executor = container.get("tool_executor")

    assert runtime_dispatcher._tool_executor is tool_executor


def test_live_agent_loop_uses_canonical_tool_executor():
    container = ServiceContainer()
    register_services(container)

    agent_loop = container.get("agent_loop")
    tool_executor = container.get("tool_executor")

    assert agent_loop.tool_executor is tool_executor


def test_live_governance_services_are_singletons_within_container():
    container = ServiceContainer()
    register_services(container)

    assert container.get("action_journal") is container.get(
        "action_journal"
    )
    assert container.get("confirmation_policy") is container.get(
        "confirmation_policy"
    )
    assert container.get("tool_executor") is container.get(
        "tool_executor"
    )
    assert container.get("compensation_coordinator") is container.get(
        "compensation_coordinator"
    )
    assert container.get("post_compensation_verifier") is container.get(
        "post_compensation_verifier"
    )


def test_live_tool_executor_and_compensation_share_same_journal():
    container = ServiceContainer()
    register_services(container)

    tool_executor = container.get("tool_executor")
    compensation_coordinator = container.get(
        "compensation_coordinator"
    )
    action_journal = container.get("action_journal")

    assert tool_executor._action_journal is action_journal
    assert compensation_coordinator.action_journal is action_journal
