"""
Acceptance tests for the IMP-012 canonical HTTP route.
"""

from unittest.mock import Mock, patch

from server.routers.canonical import canonical_request


def test_canonical_route_uses_published_http_adapter():
    adapter = Mock()

    adapter.handle.return_value = {
        "task_id": "task-001",
        "status": "Completed",
        "result_payload": {
            "answer": "ok",
        },
        "response_timestamp": "2026-01-01T00:00:00+00:00",
    }

    payload = {
        "query_string": "test request",
        "session_id": "session-001",
        "client_metadata": {
            "client": "test",
        },
    }

    with patch(
        "server.routers.canonical.get_http_adapter",
        return_value=adapter,
    ):
        result = canonical_request(payload)

    adapter.handle.assert_called_once_with(payload)

    assert result == adapter.handle.return_value

    print(
        "PASS: "
        "test_canonical_route_uses_published_http_adapter"
    )


def test_canonical_route_does_not_construct_runtime_subsystems():
    import inspect
    import server.routers.canonical as module

    source = inspect.getsource(module)

    forbidden = (
        "DecisionEngine(",
        "TaskEngine(",
        "AgentLoop(",
        "ToolRegistry(",
        "KernelInterface(",
        "RuntimeDispatcher(",
        "HTTPAdapter(",
    )

    for token in forbidden:
        assert token not in source, (
            f"Route constructs runtime subsystem: {token}"
        )

    print(
        "PASS: "
        "test_canonical_route_does_not_construct_runtime_subsystems"
    )


if __name__ == "__main__":
    tests = [
        test_canonical_route_uses_published_http_adapter,
        test_canonical_route_does_not_construct_runtime_subsystems,
    ]

    passed = 0

    for test in tests:
        test()
        passed += 1

    print()
    print(
        f"IMP-012 canonical HTTP route tests passed: "
        f"{passed}/{len(tests)}"
    )
