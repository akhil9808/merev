from __future__ import annotations
from core.kernel.execution.execution_runtime import ExecutionState

from types import SimpleNamespace

from core.completion import CompletionContract
from core.task_engine import TaskEngine
from core.kernel.execution.execution_runtime import ExecutionResult, ExecutionState


class FakeCheckpointManager:

    def __init__(self):
        self.created = []

    def create_task(self, goal):
        self.created.append(goal)
        return "created-task-id"

    def save_step(self, *args, **kwargs):
        return None


class FakePlanningEngine:

    def prepare_plan(self, user_goal, original_query=None):
        step = SimpleNamespace(task=user_goal)

        plan = SimpleNamespace(
            plan_id="plan-001",
            steps=[step],
        )

        return plan, 0.0


class FakeAgentLoop:
    def __init__(self, output="successful result"):
        self.output = output

    def run(
        self,
        step,
        tool_registry,
        state=None,
        from_task_engine=False,
        task_id=None,
        session_id=None,
        **kwargs,
    ):
        assert from_task_engine is True
        self.last_execution_result = ExecutionResult(
            execution_id=task_id or "test-execution",
            state=ExecutionState.COMPLETED,
            output=self.output,
            metadata={},
        )
        return "successful result"


class FakeToolRegistry:
    pass


def _engine():
    return TaskEngine(
        checkpoint_manager=FakeCheckpointManager(),
        planning_engine=FakePlanningEngine(),
    )


def test_taskengine_rejects_unverified_completion(tmp_path):
    missing = tmp_path / "missing.txt"

    contract = CompletionContract(
        objective="Create verified result",
        success_criteria=(f"exists:{missing}",),
        verification_methods=("filesystem",),
    )

    result = _engine().run(
        "scheduled work",
        FakeAgentLoop(),
        FakeToolRegistry(),
        completion_contract=contract,
    )

    assert result.startswith(
        "[TaskEngine] Completion not verified:"
    )


def test_taskengine_preserves_result_when_completion_is_verified(tmp_path):
    existing = tmp_path / "result.txt"
    existing.write_text("verified", encoding="utf-8")

    contract = CompletionContract(
        objective="Create verified result",
        success_criteria=(f"exists:{existing}",),
        verification_methods=("filesystem",),
    )

    result = _engine().run(
        "scheduled work",
        FakeAgentLoop(),
        FakeToolRegistry(),
        completion_contract=contract,
    )

    assert result == "successful result"


