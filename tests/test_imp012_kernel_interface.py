"""
Dependency-free acceptance tests for IMP-012 KernelInterface.
"""

from __future__ import annotations

import sys
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]

if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(
        0,
        str(REPOSITORY_ROOT),
    )


from api.contracts import (
    APIStatus,
    CanonicalAPIRequest,
    CanonicalAPIResponse,
)

from core.kernel.kernel_interface import (
    KernelInterface,
)


class FakeDecisionEngine:
    def __init__(
        self,
        outcome="Proceed",
        target="task_engine",
    ):
        self.outcome = outcome
        self.target = target
        self.calls = []

    def evaluate_request(
        self,
        query,
        context=None,
    ):
        self.calls.append(
            {
                "query": query,
                "context": context,
            }
        )

        return SimpleNamespace(
            outcome=self.outcome,
            target=self.target,
            intent="think",
        )

    def get_request_routing(
        self,
        intent,
        outcome,
    ):
        routing = {
            "Proceed": "task_engine",
            "Split": "task_engine",
            "Clarify": "conversation",
        }

        return routing.get(
            outcome,
            self.target,
        )

    def get_outcome_routing(
        self,
        outcome,
    ):
        return self.get_request_routing(
            intent="think",
            outcome=outcome,
        )


def make_request():
    return CanonicalAPIRequest(
        query_string="test request",
        session_id="session-001",
        client_metadata={
            "client": "test",
        },
        request_timestamp=datetime.now(
            timezone.utc
        ),
    )


def test_kernel_interface_requires_decision_engine():

    try:
        KernelInterface(
            decision_engine=None,
            dispatcher=lambda target, request, decision: None,
        )

    except ValueError:
        return

    raise AssertionError(
        "KernelInterface must require a decision engine."
    )


def test_kernel_interface_requires_callable_dispatcher():

    try:
        KernelInterface(
            decision_engine=FakeDecisionEngine(),
            dispatcher=None,
        )

    except TypeError:
        return

    raise AssertionError(
        "KernelInterface must require callable dispatcher."
    )


def test_kernel_interface_requires_canonical_request():

    interface = KernelInterface(
        decision_engine=FakeDecisionEngine(),
        dispatcher=lambda target, request, decision: "ok",
    )

    try:
        interface.execute(
            "not-a-canonical-request"
        )

    except TypeError:
        return

    raise AssertionError(
        "KernelInterface must reject non-canonical requests."
    )


def test_kernel_interface_calls_decision_engine():

    decision = FakeDecisionEngine()

    interface = KernelInterface(
        decision_engine=decision,
        dispatcher=lambda target, request, payload: "ok",
    )

    request = make_request()

    interface.execute(
        request
    )

    assert len(
        decision.calls
    ) == 1

    call = decision.calls[0]

    assert (
        call["query"]
        == request.query_string
    )

    assert (
        call["context"]["source"]
        == "api"
    )

    assert (
        call["context"]["session_id"]
        == request.session_id
    )

    assert (
        call["context"]["metadata"]
        == request.client_metadata
    )


def test_kernel_interface_dispatches_canonical_target():

    captured = {}

    def dispatcher(
        target,
        request,
        decision,
    ):
        captured["target"] = target
        captured["request"] = request
        captured["decision"] = decision

        return "executed"

    decision = FakeDecisionEngine(
        outcome="Proceed",
        target="task_engine",
    )

    interface = KernelInterface(
        decision_engine=decision,
        dispatcher=dispatcher,
    )

    request = make_request()

    response = interface.execute(
        request
    )

    assert (
        captured["target"]
        == "task_engine"
    )

    dispatched_request = captured["request"]

    assert dispatched_request.query_string == request.query_string
    assert dispatched_request.session_id == request.session_id
    assert (
        dispatched_request.client_metadata["client"]
        == request.client_metadata["client"]
    )

    assert (
        captured["decision"].outcome
        == "Proceed"
    )

    assert isinstance(
        response,
        CanonicalAPIResponse,
    )

    assert (
        response.status
        is APIStatus.COMPLETED
    )

    assert (
        response.result_payload
        == "executed"
    )

    assert isinstance(
        response.task_id,
        str,
    )

    assert response.task_id.strip()

    assert isinstance(
        response.response_timestamp,
        datetime,
    )


def test_kernel_interface_rejects_routing_mismatch():

    decision = FakeDecisionEngine(
        outcome="Proceed",
        target="conversation",
    )

    interface = KernelInterface(
        decision_engine=decision,
        dispatcher=lambda target, request, payload: "should-not-run",
    )

    try:
        interface.execute(
            make_request()
        )

    except RuntimeError as exc:

        assert (
            "Decision payload target mismatch"
            in str(exc)
        )

        return

    raise AssertionError(
        "Routing mismatch must raise RuntimeError."
    )


def test_kernel_interface_normalizes_dispatch_failure():

    def failing_dispatcher(
        target,
        request,
        decision,
    ):
        raise RuntimeError(
            "runtime failure"
        )

    interface = KernelInterface(
        decision_engine=FakeDecisionEngine(),
        dispatcher=failing_dispatcher,
    )

    request = make_request()

    response = interface.execute(
        request
    )

    assert isinstance(
        response,
        CanonicalAPIResponse,
    )

    assert (
        response.status
        is APIStatus.FAILED
    )

    assert isinstance(
        response.result_payload,
        dict,
    )

    assert (
        "runtime failure"
        in response.result_payload["error"]
    )

    assert isinstance(
        response.task_id,
        str,
    )

    assert response.task_id.strip()

    assert isinstance(
        response.response_timestamp,
        datetime,
    )


def test_kernel_interface_does_not_construct_runtime_subsystems():

    source = Path(
        REPOSITORY_ROOT,
        "core",
        "kernel",
        "kernel_interface.py",
    ).read_text(
        encoding="utf-8-sig"
    )

    forbidden_construction = [
        "AgentLoop(",
        "TaskEngine(",
        "MemoryHub(",
        "ToolRegistry(",
        "StateManager(",
        "KnowledgeEngine(",
        "LearningEngine(",
    ]

    violations = [
        token
        for token in forbidden_construction
        if token in source
    ]

    assert not violations, (
        "KernelInterface must not construct "
        f"runtime subsystems: {violations}"
    )


def run_tests():

    tests = [
        test_kernel_interface_requires_decision_engine,
        test_kernel_interface_requires_callable_dispatcher,
        test_kernel_interface_requires_canonical_request,
        test_kernel_interface_calls_decision_engine,
        test_kernel_interface_dispatches_canonical_target,
        test_kernel_interface_rejects_routing_mismatch,
        test_kernel_interface_normalizes_dispatch_failure,
        test_kernel_interface_does_not_construct_runtime_subsystems,
    ]

    failures = []

    for test in tests:

        try:

            test()

            print(
                "PASS:",
                test.__name__,
            )

        except Exception as exc:

            failures.append(
                (
                    test.__name__,
                    exc,
                )
            )

            print(
                "FAIL:",
                test.__name__,
                "->",
                repr(exc),
            )

    print()

    print(
        "IMP-012 KernelInterface tests passed: "
        f"{len(tests) - len(failures)}"
        f"/{len(tests)}"
    )

    if failures:

        print()

        for name, exc in failures:

            print(
                "FAILED:",
                name,
                "->",
                repr(exc),
            )

        raise SystemExit(1)


if __name__ == "__main__":
    run_tests()
