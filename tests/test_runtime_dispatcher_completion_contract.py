from datetime import datetime, timezone

import pytest

from api.contracts import CanonicalAPIRequest
from core.completion import CompletionContract
from core.kernel.runtime_dispatcher import RuntimeDispatcher


class StubTaskEngine:
    def __init__(self):
        self.calls = []

    def run(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return "ok"


def make_request(metadata=None):
    return CanonicalAPIRequest(
        query_string="test task",
        session_id="test-session",
        client_metadata=metadata or {},
        request_timestamp=datetime.now(timezone.utc),
    )


def make_dispatcher():
    task_engine = StubTaskEngine()
    dispatcher = RuntimeDispatcher(
        task_engine=task_engine,
        agent_loop=object(),
        tool_registry=object(),
    )
    return dispatcher, task_engine


def test_dispatch_task_transports_typed_completion_contract():
    dispatcher, task_engine = make_dispatcher()

    contract = CompletionContract(
        objective="create artifact",
        success_criteria=("exists:result.txt",),
        verification_methods=("filesystem",),
    )

    request = make_request({
        "_completion_contract": contract,
    })

    result = dispatcher.dispatch_task(
        request,
        "task-123",
    )

    assert result.result == "ok"
    assert result.completion_contract_supplied is True
    assert result.completion_verified is False
    assert len(task_engine.calls) == 1
    assert task_engine.calls[0][1]["completion_contract"] is contract


def test_dispatch_without_contract_preserves_none():
    dispatcher, task_engine = make_dispatcher()

    result = dispatcher.dispatch_task(
        make_request(),
        "task-123",
    )

    assert result == "ok"
    assert "completion_contract" not in task_engine.calls[0][1]
    assert "completion_state" not in task_engine.calls[0][1]


def test_untyped_completion_contract_is_rejected():
    dispatcher, _ = make_dispatcher()

    request = make_request({
        "_completion_contract": {
            "objective": "fake",
        },
    })

    with pytest.raises(TypeError):
        dispatcher.dispatch_task(
            request,
            "task-123",
        )
