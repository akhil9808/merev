"""
Dependency-free acceptance tests for the IMP-012 HTTP adapter.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(
        0,
        str(REPO_ROOT),
    )

from api.contracts import (
    APIStatus,
    CanonicalAPIRequest,
    CanonicalAPIResponse,
)
from api.http.adapter import HTTPAdapter
from core.kernel.kernel_interface import KernelInterface


class FakeDecisionPayload:
    def __init__(
        self,
        outcome="direct_response",
        target="runtime",
    ):
        self.outcome = outcome
        self.target = target
        self.intent = "chat"


class FakeDecisionEngine:
    def evaluate_request(
        self,
        query,
        context=None,
    ):
        return FakeDecisionPayload()

    def get_request_routing(
        self,
        intent,
        outcome,
    ):
        return "runtime"

    def get_outcome_routing(
        self,
        outcome,
    ):
        return "runtime"


def make_kernel(
    dispatcher=None,
):
    if dispatcher is None:
        def dispatcher(
            target,
            request,
            decision_payload,
        ):
            return {
                "echo": request.query_string,
                "target": target,
            }

    return KernelInterface(
        decision_engine=FakeDecisionEngine(),
        dispatcher=dispatcher,
    )


def test_http_adapter_requires_kernel_interface():
    try:
        HTTPAdapter(
            kernel_interface=object(),
        )
    except TypeError:
        pass
    else:
        raise AssertionError(
            "HTTPAdapter must require KernelInterface."
        )


def test_http_adapter_requires_mapping_payload():
    adapter = HTTPAdapter(
        make_kernel()
    )

    try:
        adapter.handle(
            "invalid payload"
        )
    except TypeError:
        pass
    else:
        raise AssertionError(
            "HTTPAdapter must reject non-mapping payloads."
        )


def test_http_adapter_normalizes_request():
    captured = {}

    def dispatcher(
        target,
        request,
        decision_payload,
    ):
        captured["target"] = target
        captured["request"] = request
        captured["decision_payload"] = (
            decision_payload
        )

        return {
            "ok": True,
        }

    adapter = HTTPAdapter(
        make_kernel(
            dispatcher=dispatcher,
        )
    )

    adapter.handle(
        {
            "query_string": "hello nexora",
            "session_id": "session-001",
            "client_metadata": {
                "client": "test",
            },
        }
    )

    request = captured["request"]

    assert isinstance(
        request,
        CanonicalAPIRequest,
    )

    assert (
        request.query_string
        == "hello nexora"
    )

    assert (
        request.session_id
        == "session-001"
    )

    assert (
        request.client_metadata["client"]
        == "test"
    )

    assert isinstance(
        request.request_timestamp,
        datetime,
    )


def test_http_adapter_executes_kernel_interface():
    calls = []

    def dispatcher(
        target,
        request,
        decision_payload,
    ):
        calls.append(
            (
                target,
                request,
                decision_payload,
            )
        )

        return {
            "result": "executed",
        }

    adapter = HTTPAdapter(
        make_kernel(
            dispatcher=dispatcher,
        )
    )

    result = adapter.handle(
        {
            "query_string": "execute this",
            "session_id": "session-002",
        }
    )

    assert len(calls) == 1

    assert (
        result["status"]
        == APIStatus.COMPLETED.value
    )

    assert (
        result["result_payload"]
        == {
            "result": "executed",
        }
    )


def test_http_adapter_serializes_response():
    response = CanonicalAPIResponse(
        task_id="task-001",
        status=APIStatus.COMPLETED,
        result_payload={
            "answer": 42,
        },
        response_timestamp=datetime.now(
            timezone.utc
        ),
    )

    result = (
        HTTPAdapter._serialize_response(
            response
        )
    )

    assert result["task_id"] == "task-001"

    assert (
        result["status"]
        == "Completed"
    )

    assert (
        result["result_payload"]
        == {
            "answer": 42,
        }
    )

    assert isinstance(
        result["response_timestamp"],
        str,
    )


def test_http_adapter_preserves_failed_response():
    def failing_dispatcher(
        target,
        request,
        decision_payload,
    ):
        raise RuntimeError(
            "execution failed"
        )

    adapter = HTTPAdapter(
        make_kernel(
            dispatcher=failing_dispatcher,
        )
    )

    result = adapter.handle(
        {
            "query_string": "fail",
            "session_id": "session-003",
        }
    )

    assert (
        result["status"]
        == APIStatus.FAILED.value
    )

    assert (
        result["result_payload"]["error"]
        == "execution failed"
    )


def test_http_adapter_does_not_construct_runtime_subsystems():
    source = (
        Path(
            HTTPAdapter.__module__.replace(
                ".",
                "/",
            )
            + ".py"
        )
    )

    if not source.exists():
        source = (
            REPO_ROOT
            / "api"
            / "http"
            / "adapter.py"
        )

    text = source.read_text(
        encoding="utf-8-sig"
    )

    forbidden = (
        "CognitivePipeline(",
        "RuntimeKernel(",
        "AgentLoop(",
        "TaskEngine(",
        "MemoryHub(",
        "ToolRegistry(",
        "FastAPI(",
    )

    for pattern in forbidden:
        assert pattern not in text


def run_tests():
    tests = [
        test_http_adapter_requires_kernel_interface,
        test_http_adapter_requires_mapping_payload,
        test_http_adapter_normalizes_request,
        test_http_adapter_executes_kernel_interface,
        test_http_adapter_serializes_response,
        test_http_adapter_preserves_failed_response,
        test_http_adapter_does_not_construct_runtime_subsystems,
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
        "IMP-012 HTTP adapter tests passed: "
        f"{len(tests) - len(failures)}"
        f"/{len(tests)}"
    )

    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    run_tests()
