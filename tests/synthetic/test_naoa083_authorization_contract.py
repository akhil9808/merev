"""
NAOA-083 — Canonical Tool Authorization Contract Tests

First executable implementation cycle for NAOA-077 / NAOA-078.

These tests intentionally exercise existing production boundaries.
They do not introduce a second authorization architecture.
"""

from unittest.mock import Mock

import pytest

from core.execution.tool_executor import ToolExecutor
from core.runtime.permission_manager import (
    AgentPermissions,
    PermissionManager,
)
from core.kernel.execution.execution_runtime import (
    ExecutionContext,
    ExecutionEnforcementResult,
    ExecutionRuntime,
)


def make_context(
    *,
    execution_id="naoa083-execution",
    capability_type="file_write",
    agent_name="naoa083-agent",
):
    return ExecutionContext(
        execution_id=execution_id,
        plan_id="naoa083-plan",
        step_id="naoa083-step",
        capability_type=capability_type,
        inputs={"path": "synthetic-target"},
        metadata={
            "original_query": "NAOA-083 synthetic authorization test",
            "agent_name": agent_name,
        },
    )


def make_permission_manager(
    *,
    agent_name="naoa083-agent",
    allow_file_write=False,
):
    manager = PermissionManager()

    manager.register_permissions(
        AgentPermissions(
            agent_name=agent_name,
            allow_file_write=allow_file_write,
        )
    )

    return manager


class AllowingResourceEnforcer:
    def enforce(self, context, policy):
        return ExecutionEnforcementResult(
            allowed=True,
            reason="synthetic resource allow",
        )


class DenyingResourceEnforcer:
    def enforce(self, context, policy):
        return ExecutionEnforcementResult(
            allowed=False,
            reason="synthetic resource denial",
        )


class BrokenResourceEnforcer:
    def enforce(self, context, policy):
        raise RuntimeError("synthetic enforcement failure")


def make_registry():
    registry = Mock()
    registry.get_required_capability.return_value = "file_write"
    registry.execute.return_value = {
        "status": "success",
        "data": "synthetic execution",
    }
    return registry


# ---------------------------------------------------------------------------
# AUTH-001
# ---------------------------------------------------------------------------

def test_auth001_authorized_execution_reaches_registry():
    """
    Baseline execution path.

    Resource authorization allows the operation, so ToolExecutor may reach
    the supplied ToolRegistry.
    """

    registry = make_registry()

    runtime = ExecutionRuntime(
        resource_enforcer=AllowingResourceEnforcer()
    )

    context = make_context()

    resource_result = runtime.enforce_resource_policy(context)

    assert resource_result.allowed is True

    permission_manager = make_permission_manager(
        allow_file_write=True,
    )

    executor = ToolExecutor(
        registry,
        permission_manager=permission_manager,
    )

    response = executor.execute(
        "synthetic_tool",
        "synthetic input",
        execution_runtime=runtime,
        execution_context=context,
    )

    assert response is not None
    registry.execute.assert_called_once()


# ---------------------------------------------------------------------------
# AUTH-006
# ---------------------------------------------------------------------------

def test_auth006_missing_permission_authority_does_not_authorize_privileged_action():
    """
    Missing canonical permission authority must fail closed.

    Resource enforcement and permission authorization are separate
    boundaries. A ToolExecutor without the canonical permission manager
    must not dispatch the operation.
    """

    registry = make_registry()

    runtime = ExecutionRuntime(
        resource_enforcer=AllowingResourceEnforcer()
    )

    context = make_context()

    executor = ToolExecutor(registry)

    response = executor.execute(
        "synthetic_privileged_tool",
        "synthetic input",
        execution_runtime=runtime,
        execution_context=context,
    )

    assert response is not None
    assert response["status"] == "error"
    assert "AUTHORIZATION DENIED" in response["output"]
    registry.execute.assert_not_called()


# ---------------------------------------------------------------------------
# AUTH-007
# ---------------------------------------------------------------------------

def test_auth007_resource_allow_does_not_replace_permission_denial():
    """
    Resource ALLOW must not override permission DENY.

    This is intentionally a contract probe. The current production
    ToolExecutor has not yet demonstrated canonical permission composition.
    """

    registry = make_registry()

    runtime = ExecutionRuntime(
        resource_enforcer=AllowingResourceEnforcer()
    )

    context = make_context()

    resource_result = runtime.enforce_resource_policy(context)

    assert resource_result.allowed is True

    permission_manager = make_permission_manager(
        allow_file_write=False,
    )

    executor = ToolExecutor(
        registry,
        permission_manager=permission_manager,
    )

    response = executor.execute(
        "synthetic_privileged_tool",
        "synthetic input",
        execution_runtime=runtime,
        execution_context=context,
    )

    assert response is not None
    assert response["status"] == "error"
    assert "Permission denied" in response["output"]
    registry.execute.assert_not_called()


# ---------------------------------------------------------------------------
# AUTH-012
# ---------------------------------------------------------------------------

def test_auth012_resource_denial_prevents_registry_dispatch():
    """
    An existing resource DENY must stop execution before ToolRegistry.
    """

    registry = make_registry()

    runtime = ExecutionRuntime(
        resource_enforcer=DenyingResourceEnforcer()
    )

    context = make_context()

    executor = ToolExecutor(registry)

    response = executor.execute(
        "synthetic_privileged_tool",
        "synthetic input",
        execution_runtime=runtime,
        execution_context=context,
    )

    assert response is not None
    registry.execute.assert_not_called()


# ---------------------------------------------------------------------------
# AUTH-018
# ---------------------------------------------------------------------------

def test_auth018_denied_execution_never_reaches_registry():
    """
    Canonical authorization DENY must stop execution before ToolRegistry.
    """

    registry = make_registry()

    runtime = ExecutionRuntime(
        resource_enforcer=DenyingResourceEnforcer()
    )

    context = make_context()

    executor = ToolExecutor(registry)

    executor.execute(
        "synthetic_privileged_tool",
        "synthetic input",
        execution_runtime=runtime,
        execution_context=context,
    )

    registry.execute.assert_not_called()


# ---------------------------------------------------------------------------
# AUTH-020
# ---------------------------------------------------------------------------

def test_auth020_denied_execution_never_reaches_tool_run():
    """
    A denied operation must not reach the tool's run() method.
    """

    tool = Mock()
    tool.run.return_value = {
        "status": "success",
    }

    registry = make_registry()

    registry.execute.side_effect = lambda *args, **kwargs: tool.run(
        "synthetic input"
    )

    runtime = ExecutionRuntime(
        resource_enforcer=DenyingResourceEnforcer()
    )

    context = make_context()

    executor = ToolExecutor(registry)

    executor.execute(
        "synthetic_privileged_tool",
        "synthetic input",
        execution_runtime=runtime,
        execution_context=context,
    )

    registry.execute.assert_not_called()
    tool.run.assert_not_called()


# ---------------------------------------------------------------------------
# AUTH-022
# ---------------------------------------------------------------------------

def test_auth022_tool_executor_requires_registry():
    with pytest.raises(ValueError):
        ToolExecutor(None)


# ---------------------------------------------------------------------------
# AUTH-023
# ---------------------------------------------------------------------------

def test_auth023_execution_context_is_canonical():
    context = make_context()

    assert context.execution_id == "naoa083-execution"
    assert context.plan_id == "naoa083-plan"
    assert context.step_id == "naoa083-step"
    assert context.capability_type == "file_write"

    assert (
        context.metadata["original_query"]
        == "NAOA-083 synthetic authorization test"
    )


# ---------------------------------------------------------------------------
# AUTH-034
# ---------------------------------------------------------------------------

def test_auth034_resource_authority_failure_does_not_silently_allow():
    """
    An authorization/enforcement component failure must not silently become
    an ALLOW result.
    """

    runtime = ExecutionRuntime(
        resource_enforcer=BrokenResourceEnforcer()
    )

    context = make_context()

    with pytest.raises(RuntimeError):
        runtime.enforce_resource_policy(context)

