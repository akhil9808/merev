from __future__ import annotations

import tempfile
from pathlib import Path

from core.completion import CompletionContract
from core.events.schemas import EventType
from core.task_engine import TaskEngine
from core.kernel.execution.execution_runtime import ExecutionResult, ExecutionState


class FakeCheckpointManager:
    def create_task(self, goal: str) -> str:
        return "task-test-1"

    def save_step(self, *args, **kwargs) -> None:
        pass


class FakeEventBus:
    def __init__(self) -> None:
        self.events = []

    def publish(self, event) -> None:
        self.events.append(event)


class FakeAgentLoop:
    def run(self, *args, **kwargs) -> ExecutionResult:
        self.last_execution_result = ExecutionResult(
            execution_id=kwargs.get("task_id") or "test-execution",
            state=ExecutionState.COMPLETED,
            output="step completed",
            metadata={},
        )
        return "step completed"


class FakeStep:
    step_id = "step-1"
    task = "Create result"
    original_query = "Create result"
    capability = None
    dependencies = ()
    parallel_eligible = False
    retry_limit = 0
    fallback_step_id = None
    inputs = {}
    metadata = {}


class FakePlan:
    plan_id = "plan-test-1"
    goal = "Create result"
    steps = (FakeStep(),)
    metadata = {}


class FakePlanningEngine:
    def prepare_plan(self, *args, **kwargs):
        return FakePlan(), None


def build_engine(event_bus: FakeEventBus) -> TaskEngine:
    return TaskEngine(
        checkpoint_manager=FakeCheckpointManager(),
        planning_engine=FakePlanningEngine(),
        event_bus=event_bus,
    )


def test_verified_completion_publishes_task_completed_with_evidence() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "result.txt"
        path.write_text("verified", encoding="utf-8")

        contract = CompletionContract(
            objective="Create verified result",
            success_criteria=(f"exists:{path}",),
            verification_methods=("filesystem",),
        )

        event_bus = FakeEventBus()
        engine = build_engine(event_bus)

        state = {}

        result = engine.run(
            "Create verified result",
            FakeAgentLoop(),
            object(),
            session_id="session-test-1",
            task_id="task-test-1",
            completion_contract=contract,
            completion_state=state,
        )

        assert result == "step completed"
        assert state["verified"] is True
        assert len(event_bus.events) == 2

        event = event_bus.events[-1]
        assert event.event_type is EventType.TASK_COMPLETED
        assert event.payload["completion_verified"] is True
        assert event.payload["completion_outcome"] == "VERIFIED"
        assert event.payload["evidence_bundle"]["final_outcome"] == "VERIFIED"
        assert len(event.payload["evidence_bundle"]["evidence"]) == 1


def test_unverified_completion_publishes_task_failed_with_evidence() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "missing.txt"

        contract = CompletionContract(
            objective="Create verified result",
            success_criteria=(f"exists:{path}",),
            verification_methods=("filesystem",),
        )

        event_bus = FakeEventBus()
        engine = build_engine(event_bus)

        state = {}

        result = engine.run(
            "Create verified result",
            FakeAgentLoop(),
            object(),
            session_id="session-test-1",
            task_id="task-test-1",
            completion_contract=contract,
            completion_state=state,
        )

        assert result.startswith("[TaskEngine] Completion not verified:")
        assert state["verified"] is False
        assert len(event_bus.events) == 2

        event = event_bus.events[-1]
        assert event.event_type is EventType.TASK_FAILED
        assert event.payload["completion_verified"] is False
        assert event.payload["completion_outcome"] == "FAILED"
        assert event.payload["evidence_bundle"]["final_outcome"] == "FAILED"


def test_no_completion_contract_preserves_existing_event_behavior() -> None:
    event_bus = FakeEventBus()
    engine = build_engine(event_bus)

    result = engine.run(
        "Create result",
        FakeAgentLoop(),
        object(),
        session_id="session-test-1",
        task_id="task-test-1",
    )

    assert result == "step completed"
    assert len(event_bus.events) == 1
    assert event_bus.events[0].event_type is EventType.PLAN_CREATED


