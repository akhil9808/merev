"""
IMP-011 provider abstraction contract tests.

Permanent dependency-free contract tests for the canonical provider
abstraction. Run directly with:

    python tests/manual/test_imp011_provider_contract.py
"""

from __future__ import annotations

import inspect
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from providers import (
    BaseProvider,
    CallPayload,
    LivenessReport,
    OllamaProvider,
    ProviderError,
    ProviderErrorCode,
    ProviderRegistration,
    ProviderResponse,
)


def _expect_immutable(instance, attribute: str, value) -> None:
    try:
        setattr(instance, attribute, value)
    except (FrozenInstanceError, AttributeError, TypeError):
        return

    raise AssertionError(
        f"{type(instance).__name__}.{attribute} unexpectedly mutable."
    )


def test_base_provider_is_abstract() -> None:
    assert inspect.isabstract(BaseProvider), (
        "BaseProvider must remain abstract."
    )

    try:
        BaseProvider()
    except TypeError:
        pass
    else:
        raise AssertionError(
            "BaseProvider was instantiated despite abstract contracts."
        )


def test_base_provider_declares_required_contracts() -> None:
    required = {
        "configure",
        "execute_call",
        "check_liveness",
    }

    for name in required:
        member = getattr(BaseProvider, name, None)

        assert member is not None, (
            f"BaseProvider missing required method: {name}"
        )

        assert getattr(
            member,
            "__isabstractmethod__",
            False,
        ), (
            f"BaseProvider.{name} must remain abstract."
        )


def test_ollama_provider_conforms_to_base_provider() -> None:
    assert issubclass(
        OllamaProvider,
        BaseProvider,
    ), (
        "OllamaProvider must inherit from BaseProvider."
    )

    assert not inspect.isabstract(
        OllamaProvider
    ), (
        "OllamaProvider must implement all BaseProvider contracts."
    )

    provider = OllamaProvider()

    assert isinstance(
        provider,
        BaseProvider,
    )

    for name in (
        "configure",
        "execute_call",
        "check_liveness",
    ):
        assert callable(
            getattr(provider, name, None)
        ), (
            f"OllamaProvider missing callable {name}."
        )


def test_provider_error_taxonomy_matches_architecture() -> None:
    expected = {
        "ProviderError",
        "NetworkError",
        "TimeoutError",
    }

    actual = {
        code.value
        for code in ProviderErrorCode
    }

    assert actual == expected, (
        "Provider error taxonomy drifted: "
        f"expected={expected}, actual={actual}"
    )


def test_provider_error_contract() -> None:
    error = ProviderError(
        code=ProviderErrorCode.NETWORK_ERROR,
        diagnostic="network unavailable",
        raw_exception_type="ConnectionError",
    )

    assert error.code is ProviderErrorCode.NETWORK_ERROR
    assert error.diagnostic == "network unavailable"
    assert error.raw_exception_type == "ConnectionError"


def test_call_payload_contract() -> None:
    source_parameters = {
        "model": "test-model",
        "messages": [
            {
                "role": "user",
                "content": "hello",
            }
        ],
    }

    payload = CallPayload(
        operation="chat",
        parameters=source_parameters,
    )

    assert payload.operation == "chat"
    assert payload.parameters["model"] == "test-model"

    _expect_immutable(
        payload,
        "operation",
        "changed",
    )

    try:
        payload.parameters["model"] = "changed"
    except TypeError:
        pass
    else:
        raise AssertionError(
            "CallPayload.parameters must be immutable."
        )


def test_provider_response_contract() -> None:
    success = ProviderResponse(
        success=True,
        data={"message": {"content": "ok"}},
    )

    assert success.success is True
    assert success.data["message"]["content"] == "ok"
    assert success.error_code is None

    failure = ProviderResponse(
        success=False,
        error_code=ProviderErrorCode.PROVIDER_ERROR.value,
        diagnostic="provider failed",
    )

    assert failure.success is False
    assert failure.error_code == "ProviderError"
    assert failure.diagnostic == "provider failed"


def test_provider_response_preserves_canonical_chat_shape() -> None:
    response = ProviderResponse(
        success=True,
        data={
            "content": "ok",
        },
    )

    assert response.success is True
    assert response.data == {
        "content": "ok",
    }
    assert response.data["content"] == "ok"

def test_liveness_report_contract() -> None:
    report = LivenessReport(
        provider_id="ollama",
        alive=True,
        latency_ms=12.5,
    )

    assert report.provider_id == "ollama"
    assert report.alive is True
    assert report.latency_ms == 12.5

    _expect_immutable(
        report,
        "provider_id",
        "changed",
    )


def test_provider_registration_contract() -> None:
    registration = ProviderRegistration(
        provider_id="ollama",
        supported_models=(
            "qwen2.5:3b",
            "qwen3:8b",
        ),
        latency_bounds_ms={
            "min": 0,
            "max": 2000,
        },
        parameter_schemas={
            "chat": {
                "model": "str",
                "messages": "list",
            }
        },
    )

    assert registration.provider_id == "ollama"

    assert registration.supported_models == (
        "qwen2.5:3b",
        "qwen3:8b",
    )

    assert registration.latency_bounds_ms["max"] == 2000

    assert "chat" in registration.parameter_schemas

    _expect_immutable(
        registration,
        "provider_id",
        "changed",
    )


def run_tests() -> None:
    tests = [
        test_base_provider_is_abstract,
        test_base_provider_declares_required_contracts,
        test_ollama_provider_conforms_to_base_provider,
        test_provider_error_taxonomy_matches_architecture,
        test_provider_error_contract,
        test_call_payload_contract,
        test_provider_response_contract,
        test_provider_response_preserves_canonical_chat_shape,
        test_liveness_report_contract,
        test_provider_registration_contract,
    ]

    passed = 0

    for test in tests:
        test()
        passed += 1
        print(f"PASS: {test.__name__}")

    print()
    print(
        f"IMP-011 provider contract tests passed: "
        f"{passed}/{len(tests)}"
    )


if __name__ == "__main__":
    run_tests()
