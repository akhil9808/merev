import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone

from api.contracts import (
    APIStatus,
    CanonicalAPIRequest,
    CanonicalAPIResponse,
)


def assert_raises(expected_exception, function):
    try:
        function()
    except expected_exception:
        return
    except Exception as exc:
        raise AssertionError(
            f"Expected {expected_exception.__name__}, "
            f"but received {type(exc).__name__}: {exc}"
        ) from exc

    raise AssertionError(
        f"Expected {expected_exception.__name__} "
        "but no exception was raised."
    )


def test_canonical_api_request_contract():
    timestamp = datetime.now(timezone.utc)

    request = CanonicalAPIRequest(
        query_string="hello nexora",
        session_id="session-1",
        client_metadata={
            "client": "test",
        },
        request_timestamp=timestamp,
    )

    assert request.query_string == "hello nexora"
    assert request.session_id == "session-1"
    assert request.client_metadata["client"] == "test"
    assert request.request_timestamp == timestamp


def test_canonical_api_request_is_frozen():
    request = CanonicalAPIRequest(
        query_string="hello",
        session_id="session-1",
        client_metadata={},
        request_timestamp=datetime.now(timezone.utc),
    )

    def mutate():
        request.session_id = "changed"

    assert_raises(
        FrozenInstanceError,
        mutate,
    )


def test_canonical_api_request_metadata_is_immutable():
    request = CanonicalAPIRequest(
        query_string="hello",
        session_id="session-1",
        client_metadata={
            "client": "test",
        },
        request_timestamp=datetime.now(timezone.utc),
    )

    def mutate():
        request.client_metadata["client"] = "changed"

    assert_raises(
        TypeError,
        mutate,
    )


def test_canonical_api_request_rejects_empty_query():
    def create():
        CanonicalAPIRequest(
            query_string="   ",
            session_id="session-1",
            client_metadata={},
            request_timestamp=datetime.now(timezone.utc),
        )

    assert_raises(
        ValueError,
        create,
    )


def test_canonical_api_request_rejects_empty_session():
    def create():
        CanonicalAPIRequest(
            query_string="hello",
            session_id="   ",
            client_metadata={},
            request_timestamp=datetime.now(timezone.utc),
        )

    assert_raises(
        ValueError,
        create,
    )


def test_canonical_api_response_contract():
    timestamp = datetime.now(timezone.utc)

    response = CanonicalAPIResponse(
        task_id="task-1",
        status=APIStatus.COMPLETED,
        result_payload={
            "answer": "done",
        },
        response_timestamp=timestamp,
    )

    assert response.task_id == "task-1"
    assert response.status is APIStatus.COMPLETED
    assert response.result_payload == {
        "answer": "done",
    }
    assert response.response_timestamp == timestamp


def test_canonical_api_response_is_frozen():
    response = CanonicalAPIResponse(
        task_id="task-1",
        status=APIStatus.PENDING,
        result_payload=None,
        response_timestamp=datetime.now(timezone.utc),
    )

    def mutate():
        response.task_id = "changed"

    assert_raises(
        FrozenInstanceError,
        mutate,
    )


def test_canonical_api_response_rejects_invalid_status():
    def create():
        CanonicalAPIResponse(
            task_id="task-1",
            status="Completed",
            result_payload=None,
            response_timestamp=datetime.now(timezone.utc),
        )

    assert_raises(
        TypeError,
        create,
    )


def run_tests():
    tests = [
        test_canonical_api_request_contract,
        test_canonical_api_request_is_frozen,
        test_canonical_api_request_metadata_is_immutable,
        test_canonical_api_request_rejects_empty_query,
        test_canonical_api_request_rejects_empty_session,
        test_canonical_api_response_contract,
        test_canonical_api_response_is_frozen,
        test_canonical_api_response_rejects_invalid_status,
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
        "IMP-012 API contract tests passed: "
        f"{len(tests) - len(failures)}/{len(tests)}"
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
