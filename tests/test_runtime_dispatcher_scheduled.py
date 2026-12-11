from __future__ import annotations

from datetime import datetime, timezone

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
        task_id=None,
    ):
        self.calls.append(
            (
                user_goal,
                agent_loop,
                tool_registry,
                session_id,
                task_id,
            )
        )

        return "scheduled-result"


class FakeAgentLoop:
    pass


class FakeToolRegistry:
    pass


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


def make_dispatcher():
    task_engine = FakeTaskEngine()
    agent_loop = FakeAgentLoop()
    tool_registry = FakeToolRegistry()

    dispatcher = RuntimeDispatcher(
        task_engine=task_engine,
        agent_loop=agent_loop,
        tool_registry=tool_registry,
    )

    return (
        dispatcher,
        task_engine,
        agent_loop,
        tool_registry,
    )


def test_dispatch_task_preserves_task_and_session_identity():

    (
        dispatcher,
        task_engine,
        agent_loop,
        tool_registry,
    ) = make_dispatcher()

    result = dispatcher.dispatch_task(
        make_request(),
        "execution-task-001",
    )

    assert result == "scheduled-result"

    assert task_engine.calls == [
        (
            "scheduled work",
            agent_loop,
            tool_registry,
            "session-001",
            "execution-task-001",
        )
    ]


def test_dispatch_task_requires_canonical_request():

    (
        dispatcher,
        _task_engine,
        _agent_loop,
        _tool_registry,
    ) = make_dispatcher()

    try:
        dispatcher.dispatch_task(
            "invalid-request",
            "execution-task-001",
        )
    except TypeError:
        return

    raise AssertionError(
        "dispatch_task() must require CanonicalAPIRequest."
    )


def test_dispatch_task_rejects_non_string_task_id():

    (
        dispatcher,
        _task_engine,
        _agent_loop,
        _tool_registry,
    ) = make_dispatcher()

    try:
        dispatcher.dispatch_task(
            make_request(),
            123,
        )
    except TypeError:
        return

    raise AssertionError(
        "dispatch_task() must require string execution_task_id."
    )


def test_dispatch_task_rejects_empty_task_id():

    (
        dispatcher,
        _task_engine,
        _agent_loop,
        _tool_registry,
    ) = make_dispatcher()

    try:
        dispatcher.dispatch_task(
            make_request(),
            "",
        )
    except ValueError:
        return

    raise AssertionError(
        "dispatch_task() must reject empty execution_task_id."
    )


def test_normal_dispatch_remains_unchanged():

    (
        dispatcher,
        task_engine,
        agent_loop,
        tool_registry,
    ) = make_dispatcher()

    request = make_request()

    result = dispatcher.dispatch(
        "task_engine",
        request,
        object(),
    )

    assert result == "scheduled-result"

    assert task_engine.calls == [
        (
            "scheduled work",
            agent_loop,
            tool_registry,
            "session-001",
            None,
        )
    ]
