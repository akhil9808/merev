"""RECON-09H dependency execution-gate regression tests."""

from types import SimpleNamespace

from core.task_engine import TaskEngine
from core.kernel.execution.execution_runtime import ExecutionState


class FakeCheckpointManager:
    def create_task(self, goal):
        return "recon09h-task"

    def save_step(self, *args, **kwargs):
        return None


class FakePlanningEngine:
    def __init__(self, plan):
        self.plan = plan

    def prepare_plan(self, user_goal, original_query=None):
        return self.plan, SimpleNamespace()


def make_step(step_id, task, dependencies=()):
    return SimpleNamespace(
        step_id=step_id,
        task=task,
        original_query=task,
        capability="general",
        dependencies=tuple(dependencies),
    )


def make_plan(*steps):
    return SimpleNamespace(
        plan_id="recon09h-plan",
        goal="recon09h",
        steps=tuple(steps),
    )


def make_engine(plan):
    return TaskEngine(
        checkpoint_manager=FakeCheckpointManager(),
        planning_engine=FakePlanningEngine(plan),
        event_bus=None,
    )


def test_dependency_gate_blocks_missing_dependency():
    """A declared dependency absent from dependency_outputs blocks execution."""

    second = make_step(
        "step-2",
        "second",
        dependencies=("step-1",),
    )

    engine = make_engine(make_plan(second))
    calls = []

    class FakeAgentLoop:
        last_execution_result = None

        def run(self, step, tool_registry, **kwargs):
            calls.append(step)
            return "SHOULD NOT EXECUTE"

    agent_loop = FakeAgentLoop()

    result = engine.run(
        "recon09h",
        agent_loop=agent_loop,
        tool_registry={},
    )

    assert calls == []
    assert len(engine.step_records) == 1

    blocked = engine.step_records[0]

    assert blocked.success is False
    assert blocked.metadata["dependency_gate"] is True
    assert blocked.metadata["blocked"] is True
    assert blocked.metadata["missing_dependencies"] == ["step-1"]
    assert "step-1" in result


def test_dependency_gate_allows_satisfied_dependency():
    """A successful prerequisite allows the dependent step to execute."""

    first = make_step("step-1", "first")
    second = make_step(
        "step-2",
        "second",
        dependencies=("step-1",),
    )

    engine = make_engine(make_plan(first, second))
    calls = []

    class FakeAgentLoop:
        last_execution_result = None

        def run(self, step, tool_registry, **kwargs):
            dependency_outputs = dict(
                kwargs.get("dependency_outputs", {})
            )

            calls.append(
                (
                    step,
                    dependency_outputs,
                )
            )

            self.last_execution_result = SimpleNamespace(
                state=ExecutionState.COMPLETED,
                execution_id=f"exec-{len(calls)}",
                output=f"completed {step}",
                metadata={
                    "score_success": True,
                    "score_usefulness": 1.0,
                    "score_confidence": 1.0,
                    "tool": None,
                },
            )

            return f"completed {step}"

    agent_loop = FakeAgentLoop()

    engine.run(
        "recon09h",
        agent_loop=agent_loop,
        tool_registry={},
    )

    assert len(calls) == 2

    assert calls[0][0] == "first"
    assert calls[1][0] == "second"

    dependency_output = calls[1][1]["step-1"]

    assert dependency_output["step_id"] == "step-1"
    assert dependency_output["success"] is True
    assert dependency_output["state"] == ExecutionState.COMPLETED.value

    assert engine.step_records[0].success is True
    assert engine.step_records[1].success is True


def test_dependency_gate_blocks_failed_dependency():
    """A failed prerequisite must never be exposed as a usable dependency."""

    first = make_step("step-1", "first")
    second = make_step(
        "step-2",
        "second",
        dependencies=("step-1",),
    )

    engine = make_engine(make_plan(first, second))
    calls = []

    class FakeAgentLoop:
        last_execution_result = None

        def run(self, step, tool_registry, **kwargs):
            calls.append(step)

            self.last_execution_result = SimpleNamespace(
                state=ExecutionState.FAILED,
                execution_id=f"exec-{len(calls)}",
                output="first failed",
                metadata={
                    "score_success": False,
                    "score_usefulness": 0.0,
                    "score_confidence": 1.0,
                    "tool": None,
                },
            )

            return "first failed"

    agent_loop = FakeAgentLoop()

    engine.run(
        "recon09h",
        agent_loop=agent_loop,
        tool_registry={},
    )

    # Existing TaskEngine retry contract retries the failed step once.
    assert calls == ["first", "first"]

    # The dependent step must never reach AgentLoop.
    assert all(call != "second" for call in calls)

    assert len(engine.step_records) == 2

    blocked = engine.step_records[1]

    assert blocked.step_id == "step-2"
    assert blocked.success is False
    assert blocked.metadata["dependency_gate"] is True
    assert blocked.metadata["blocked"] is True
    assert blocked.metadata["missing_dependencies"] == ["step-1"]


def test_dependency_gate_requires_all_dependencies():
    """Every declared dependency must be available before execution."""

    first = make_step("step-1", "first")
    second = make_step("step-2", "second")
    third = make_step(
        "step-3",
        "third",
        dependencies=("step-1", "step-2"),
    )

    engine = make_engine(make_plan(first, second, third))
    calls = []

    class FakeAgentLoop:
        last_execution_result = None

        def run(self, step, tool_registry, **kwargs):
            calls.append(step)

            self.last_execution_result = SimpleNamespace(
                state=ExecutionState.COMPLETED,
                execution_id=f"exec-{len(calls)}",
                output=f"completed {step}",
                metadata={
                    "score_success": True,
                    "score_usefulness": 1.0,
                    "score_confidence": 1.0,
                    "tool": None,
                },
            )

            return f"completed {step}"

    agent_loop = FakeAgentLoop()

    engine.run(
        "recon09h",
        agent_loop=agent_loop,
        tool_registry={},
    )

    assert calls == ["first", "second", "third"]

    third_record = engine.step_records[2]

    assert third_record.step_id == "step-3"
    assert third_record.success is True
    assert third_record.dependencies == ("step-1", "step-2")


def test_dependency_free_step_remains_executable():
    """A step without dependencies remains executable normally."""

    step = make_step("step-1", "independent")

    engine = make_engine(make_plan(step))
    calls = []

    class FakeAgentLoop:
        last_execution_result = None

        def run(self, step, tool_registry, **kwargs):
            calls.append(step)

            self.last_execution_result = SimpleNamespace(
                state=ExecutionState.COMPLETED,
                execution_id="exec-independent",
                output="independent completed",
                metadata={
                    "score_success": True,
                    "score_usefulness": 1.0,
                    "score_confidence": 1.0,
                    "tool": None,
                },
            )

            return "independent completed"

    agent_loop = FakeAgentLoop()

    result = engine.run(
        "recon09h",
        agent_loop=agent_loop,
        tool_registry={},
    )

    assert calls == ["independent"]
    assert engine.step_records[0].success is True
    assert "independent completed" in result
