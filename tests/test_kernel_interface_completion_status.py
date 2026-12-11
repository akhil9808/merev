from datetime import datetime, timezone

from api.contracts import CanonicalAPIRequest
from core.kernel.kernel_interface import (
    APIStatus,
    KernelInterface,
)
from core.kernel.runtime_dispatcher import TaskDispatchResult


class FakeDecisionPayload:
    intent = "task"
    outcome = "execute"
    target = "task_engine"


class FakeDecisionEngine:
    def evaluate_request(self, query, context=None):
        return FakeDecisionPayload()

    def get_request_routing(self, intent, outcome):
        return "task_engine"


def make_request():
    return CanonicalAPIRequest(
        query_string="test",
        session_id="session",
        client_metadata={},
        request_timestamp=datetime.now(timezone.utc),
    )


def test_normal_success_remains_completed():
    kernel = KernelInterface(
        decision_engine=FakeDecisionEngine(),
        dispatcher=lambda target, request, decision: "ordinary result",
    )

    response = kernel.execute(make_request())

    assert response.status is APIStatus.COMPLETED
    assert response.result_payload == "ordinary result"


def test_verified_completion_returns_verified_status():
    kernel = KernelInterface(
        decision_engine=FakeDecisionEngine(),
        dispatcher=lambda target, request, decision: TaskDispatchResult(
            result="verified result",
            completion_contract_supplied=True,
            completion_verified=True,
        ),
    )

    response = kernel.execute(make_request())

    assert response.status is APIStatus.VERIFIED
    assert response.result_payload == "verified result"


def test_unverified_completion_does_not_report_completed():
    kernel = KernelInterface(
        decision_engine=FakeDecisionEngine(),
        dispatcher=lambda target, request, decision: TaskDispatchResult(
            result="blocked result",
            completion_contract_supplied=True,
            completion_verified=False,
        ),
    )

    response = kernel.execute(make_request())

    assert response.status is APIStatus.FAILED
    assert response.result_payload == "blocked result"


def test_scheduled_verified_completion_returns_verified_status():
    kernel = KernelInterface(
        decision_engine=FakeDecisionEngine(),
        dispatcher=lambda target, request, decision: "unused",
    )

    kernel.set_scheduled_dispatcher(
        lambda request, execution_task_id: TaskDispatchResult(
            result="scheduled verified",
            completion_contract_supplied=True,
            completion_verified=True,
        )
    )

    response = kernel.execute_scheduled_task(
        make_request(),
        "execution-123",
    )

    assert response.status is APIStatus.VERIFIED
    assert response.result_payload == "scheduled verified"
