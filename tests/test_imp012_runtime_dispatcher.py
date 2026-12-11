"""
Dependency-free acceptance tests for the IMP-012 RuntimeDispatcher.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]

if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))


from api.contracts import CanonicalAPIRequest
from core.kernel.runtime_dispatcher import RuntimeDispatcher


class FakeTaskEngine:

    def __init__(self):
        self.calls = []

    def run(
        self,
        user_goal,
        agent_loop,
        tool_registry,
        session_id=None,
    ):
        self.calls.append(
            (
                user_goal,
                agent_loop,
                tool_registry,
                session_id,
            )
        )

        return "task-result"


class FakeAgentLoop:
    def run(
        self,
        query,
        tool_registry,
        state=None,
    ):
        return "agent-result"


class FakeToolRegistry:
    pass


class FakeDecisionPayload:
    pass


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


def test_runtime_dispatcher_requires_task_engine():

    try:
        RuntimeDispatcher(
            task_engine=None,
            agent_loop=FakeAgentLoop(),
            tool_registry=FakeToolRegistry(),
        )

    except ValueError:
        return

    raise AssertionError(
        "RuntimeDispatcher must require task_engine."
    )


def test_runtime_dispatcher_requires_agent_loop():

    try:
        RuntimeDispatcher(
            task_engine=FakeTaskEngine(),
            agent_loop=None,
            tool_registry=FakeToolRegistry(),
        )

    except ValueError:
        return

    raise AssertionError(
        "RuntimeDispatcher must require agent_loop."
    )


def test_runtime_dispatcher_requires_tool_registry():

    try:
        RuntimeDispatcher(
            task_engine=FakeTaskEngine(),
            agent_loop=FakeAgentLoop(),
            tool_registry=None,
        )

    except ValueError:
        return

    raise AssertionError(
        "RuntimeDispatcher must require tool_registry."
    )


def test_runtime_dispatcher_requires_string_target():

    dispatcher = RuntimeDispatcher(
        task_engine=FakeTaskEngine(),
        agent_loop=FakeAgentLoop(),
        tool_registry=FakeToolRegistry(),
    )

    try:
        dispatcher.dispatch(
            None,
            make_request(),
            FakeDecisionPayload(),
        )

    except TypeError:
        return

    raise AssertionError(
        "RuntimeDispatcher must require string target."
    )


def test_runtime_dispatcher_requires_canonical_request():

    dispatcher = RuntimeDispatcher(
        task_engine=FakeTaskEngine(),
        agent_loop=FakeAgentLoop(),
        tool_registry=FakeToolRegistry(),
    )

    try:
        dispatcher.dispatch(
            "task_engine",
            "invalid-request",
            FakeDecisionPayload(),
        )

    except TypeError:
        return

    raise AssertionError(
        "RuntimeDispatcher must require CanonicalAPIRequest."
    )


def test_runtime_dispatcher_dispatches_task_engine():

    task_engine = FakeTaskEngine()
    agent_loop = FakeAgentLoop()
    tool_registry = FakeToolRegistry()

    dispatcher = RuntimeDispatcher(
        task_engine=task_engine,
        agent_loop=agent_loop,
        tool_registry=tool_registry,
    )

    request = make_request()

    result = dispatcher.dispatch(
        "task_engine",
        request,
        FakeDecisionPayload(),
    )

    assert result == "task-result"

    assert task_engine.calls == [
        (
            request.query_string,
            agent_loop,
            tool_registry,
            request.session_id,
        )
    ]


def test_runtime_dispatcher_dispatches_conversation_target():

    dispatcher = RuntimeDispatcher(
        task_engine=FakeTaskEngine(),
        agent_loop=FakeAgentLoop(),
        tool_registry=FakeToolRegistry(),
    )

    result = dispatcher.dispatch(
        "conversation",
        make_request(),
        FakeDecisionPayload(),
    )

    assert result == "agent-result"


def test_runtime_dispatcher_does_not_construct_runtime_subsystems():

    source_path = (
        REPOSITORY_ROOT
        / "core"
        / "kernel"
        / "runtime_dispatcher.py"
    )

    source = source_path.read_text(
        encoding="utf-8-sig"
    )

    forbidden_construction = (
        "TaskEngine(",
        "AgentLoop(",
        "ToolRegistry(",
        "MemoryHub(",
        "DecisionEngine(",
    )

    for pattern in forbidden_construction:

        assert pattern not in source, (
            "RuntimeDispatcher must not construct "
            f"runtime subsystem: {pattern}"
        )


TESTS = (
    test_runtime_dispatcher_requires_task_engine,
    test_runtime_dispatcher_requires_agent_loop,
    test_runtime_dispatcher_requires_tool_registry,
    test_runtime_dispatcher_requires_string_target,
    test_runtime_dispatcher_requires_canonical_request,
    test_runtime_dispatcher_dispatches_task_engine,
    test_runtime_dispatcher_dispatches_conversation_target,
    test_runtime_dispatcher_does_not_construct_runtime_subsystems,
)


def main():

    passed = 0
    failures = []

    for test in TESTS:

        try:
            test()

        except Exception as exc:

            failures.append(
                (
                    test.__name__,
                    repr(exc),
                )
            )

            print(
                f"FAIL: {test.__name__} -> {exc!r}"
            )

        else:

            passed += 1

            print(
                f"PASS: {test.__name__}"
            )

    print(
        "\nIMP-012 RuntimeDispatcher tests passed: "
        f"{passed}/{len(TESTS)}"
    )

    if failures:

        print()

        for name, failure in failures:

            print(
                f"FAILED: {name} -> {failure}"
            )

        raise SystemExit(1)


if __name__ == "__main__":
    main()
