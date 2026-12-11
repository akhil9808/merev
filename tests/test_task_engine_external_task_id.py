from __future__ import annotations
from core.kernel.execution.execution_runtime import ExecutionState

from types import SimpleNamespace

from core.task_engine import TaskEngine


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
        step = SimpleNamespace(
            task=user_goal
        )

        plan = SimpleNamespace(
            plan_id="plan-001",
            steps=[step],
        )

        return plan, 0.0


class FakeAgentLoop:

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
        assert task_id == "external-task-id"
        assert session_id == "session-001"
        self.last_execution_result = SimpleNamespace(
            state=ExecutionState.COMPLETED,
            execution_id='test-agent-loop-execution',
            output='successful result',
            metadata={
                'score_success': True,
                'score_usefulness': 1.0,
                'score_confidence': 1.0,
                'tool': None,
            },
        )
        return "successful result"


class FakeToolRegistry:
    pass


def test_external_task_id_is_preserved():

    checkpoints = FakeCheckpointManager()

    engine = TaskEngine(
        checkpoint_manager=checkpoints,
        planning_engine=FakePlanningEngine(),
    )

    result = engine.run(
        "scheduled work",
        FakeAgentLoop(),
        FakeToolRegistry(),
        session_id="session-001",
        task_id="external-task-id",
    )

    assert result == "successful result"

    assert checkpoints.created == []
