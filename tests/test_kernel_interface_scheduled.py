from __future__ import annotations

from datetime import datetime, timezone

from api.contracts import (
    APIStatus,
    CanonicalAPIRequest,
)
from core.kernel.kernel_interface import (
    KernelInterface,
)


class FakeDecisionEngine:

    def evaluate_request(
        self,
        query,
        context=None,
    ):
        raise AssertionError(
            "DecisionEngine must not be invoked by "
            "execute_scheduled_task()."
        )


class FakeScheduledDispatcher:

    def __init__(self):
        self.calls = []

    def __call__(
        self,
        request,
        execution_task_id,
    ):
        self.calls.append(
            (
                request,
                execution_task_id,
            )
        )

        return "scheduled-result"


class FakeNormalDispatcher:

    def __call__(
        self,
        target,
        request,
        decision_payload,
    ):
        return "normal-result"


def make_request():
    return CanonicalAPIRequest(
        query_string="scheduled work",
        session_id="session-001",
        client_metadata={
            "source": "scheduler",
        },
        request_timestamp=datetime.now(
            timezone.utc
        ),
    )


def test_execute_scheduled_task_preserves_identity():

    scheduled = FakeScheduledDispatcher()

    interface = KernelInterface(
        decision_engine=FakeDecisionEngine(),
        dispatcher=FakeNormalDispatcher(),
    )

    interface.set_scheduled_dispatcher(
        scheduled
    )

    response = interface.execute_scheduled_task(
        make_request(),
        "execution-task-001",
    )

    assert response.status is APIStatus.COMPLETED
    assert response.result_payload == "scheduled-result"

    assert len(scheduled.calls) == 1

    request, execution_task_id = (
        scheduled.calls[0]
    )

    assert request.session_id == (
        "session-001"
    )

    assert request.query_string == (
        "scheduled work"
    )

    assert execution_task_id == (
        "execution-task-001"
    )

    # The response task identity is deliberately
    # separate from the execution task identity.
    assert response.task_id != (
        execution_task_id
    )


def test_execute_scheduled_task_requires_configuration():

    interface = KernelInterface(
        decision_engine=FakeDecisionEngine(),
        dispatcher=FakeNormalDispatcher(),
    )

    try:
        interface.execute_scheduled_task(
            make_request(),
            "execution-task-001",
        )
    except RuntimeError:
        return

    raise AssertionError(
        "Scheduled dispatcher must be configured."
    )


def test_execute_scheduled_task_rejects_bad_request():

    scheduled = FakeScheduledDispatcher()

    interface = KernelInterface(
        decision_engine=FakeDecisionEngine(),
        dispatcher=FakeNormalDispatcher(),
    )

    interface.set_scheduled_dispatcher(
        scheduled
    )

    try:
        interface.execute_scheduled_task(
            "invalid",
            "execution-task-001",
        )
    except TypeError:
        return

    raise AssertionError(
        "CanonicalAPIRequest must be required."
    )


def test_execute_scheduled_task_rejects_empty_execution_task():

    scheduled = FakeScheduledDispatcher()

    interface = KernelInterface(
        decision_engine=FakeDecisionEngine(),
        dispatcher=FakeNormalDispatcher(),
    )

    interface.set_scheduled_dispatcher(
        scheduled
    )

    try:
        interface.execute_scheduled_task(
            make_request(),
            "",
        )
    except ValueError:
        return

    raise AssertionError(
        "Empty execution task ID must be rejected."
    )


def test_normal_execute_remains_available():

    class DecisionPayload:

        outcome = "Proceed"
        target = "task_engine"
        intent = "test"

    class DecisionEngine:

        def evaluate_request(
            self,
            query,
            context=None,
        ):
            return DecisionPayload()

        def get_request_routing(
            self,
            intent,
            outcome,
        ):
            return "task_engine"

        def get_outcome_routing(
            self,
            outcome,
        ):
            return "task_engine"

    interface = KernelInterface(
        decision_engine=DecisionEngine(),
        dispatcher=FakeNormalDispatcher(),
    )

    response = interface.execute(
        make_request()
    )

    assert response.status is APIStatus.COMPLETED
    assert response.result_payload == "normal-result"
