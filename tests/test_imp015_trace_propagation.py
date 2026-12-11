from __future__ import annotations

from datetime import datetime, timezone

from api.contracts import CanonicalAPIRequest
from core.kernel.kernel_interface import KernelInterface
from core.kernel.runtime_dispatcher import RuntimeDispatcher
from core.task_engine import TaskEngine


from types import SimpleNamespace
from core.kernel.execution.execution_runtime import ExecutionState
class FakeDecisionPayload:
    outcome = "task"
    target = "task_engine"
    intent = "test"


class FakeDecisionEngine:
    def evaluate_request(self, query_string, context):
        return FakeDecisionPayload()

    def get_request_routing(self, intent, outcome):
        return "task_engine"

    def get_outcome_routing(self, outcome):
        return "task_engine"


class CapturingTaskEngine:
    def __init__(self):
        self.calls = []

    def run(self, *args, **kwargs):
        self.last_execution_result = SimpleNamespace(
            state=ExecutionState.COMPLETED,
            execution_id="test-trace-execution",
            output="step completed",
            metadata={
                "score_success": True,
                "score_usefulness": 1.0,
                "score_confidence": 1.0,
                "tool": None,
            },
        )
        self.calls.append(kwargs)
        return "ok"


class FakeCheckpointManager:
    def create_task(self, goal):
        return "task-engine-001"

    def save_step(self, *args, **kwargs):
        pass


class FakeStep:
    task = "step"


class FakePlan:
    plan_id = "plan-1"
    goal = "goal"
    steps = (FakeStep(),)
    metadata = {}


class FakePlanningEngine:
    def prepare_plan(self, *args, **kwargs):
        return FakePlan(), None


class FakeAgentLoop:
    def __init__(self):
        self.calls = []

    def run(self, *args, **kwargs):
        self.calls.append(kwargs)
        self.last_execution_result = SimpleNamespace(
            state=ExecutionState.COMPLETED,
            execution_id='test-agent-loop-execution',
            output='step completed',
            metadata={
                'score_success': True,
                'score_usefulness': 1.0,
                'score_confidence': 1.0,
                'tool': None,
            },
        )
        return "step completed"


def make_request(metadata=None):
    return CanonicalAPIRequest(
        query_string="trace test",
        session_id="session-001",
        client_metadata=metadata or {},
        request_timestamp=datetime.now(timezone.utc),
    )


def test_kernel_interface_creates_trace_context_and_dispatcher_forwards_it():
    task_engine = CapturingTaskEngine()

    dispatcher = RuntimeDispatcher(
        task_engine=task_engine,
        agent_loop=object(),
        tool_registry=object(),
    )

    interface = KernelInterface(
        decision_engine=FakeDecisionEngine(),
        dispatcher=dispatcher.dispatch,
    )

    response = interface.execute(make_request())

    assert response.task_id.strip()
    assert len(task_engine.calls) == 1

    context = task_engine.calls[0]["trace_context"]

    assert context["request_id"]
    assert context["trace_id"]
    assert context["correlation_id"]


def test_scheduled_trace_context_preserves_execution_task_identity():
    captured = {}

    def scheduled_dispatcher(request, execution_task_id):
        captured["request"] = request
        captured["execution_task_id"] = execution_task_id
        return "scheduled"

    interface = KernelInterface(
        decision_engine=FakeDecisionEngine(),
        dispatcher=lambda target, request, decision: "unused",
    )

    interface.set_scheduled_dispatcher(scheduled_dispatcher)

    interface.execute_scheduled_task(
        make_request(),
        "execution-task-001",
    )

    context = captured["request"].client_metadata["_trace_context"]

    assert captured["execution_task_id"] == "execution-task-001"
    assert context["task_id"] == "execution-task-001"
    assert context["request_id"]
    assert context["trace_id"]
    assert context["correlation_id"]


def test_task_engine_binds_resolved_task_id_and_forwards_trace_context():
    agent_loop = FakeAgentLoop()

    engine = TaskEngine(
        checkpoint_manager=FakeCheckpointManager(),
        planning_engine=FakePlanningEngine(),
        event_bus=None,
    )

    result = engine.run(
        "trace test",
        agent_loop,
        object(),
        session_id="session-001",
        trace_context={
            "request_id": "request-001",
            "trace_id": "trace-001",
            "correlation_id": "corr-001",
        },
    )

    assert result == "step completed"
    assert len(agent_loop.calls) == 1

    context = agent_loop.calls[0]["trace_context"]

    assert context == {
        "request_id": "request-001",
        "trace_id": "trace-001",
        "correlation_id": "corr-001",
        "task_id": "task-engine-001",
    }


print("PASS: IMP-015B trace propagation tests: 3/3")
