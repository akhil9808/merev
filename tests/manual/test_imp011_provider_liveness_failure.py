"""
Permanent IMP-011 provider liveness and failure acceptance tests.

Covers:
- Ollama execution success
- canonical network error normalization
- canonical timeout error normalization
- generic provider error normalization
- unconfigured provider failure
- bounded liveness success
- bounded liveness failure
- liveness timeout contract
- safe_llm_call success compatibility
- safe_llm_call retry count
- safe_llm_call diagnostic preservation
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch


# Allow direct execution from tests/manual.
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]

if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(
        0,
        str(REPOSITORY_ROOT),
    )


from core.provider_runtime_registry import ProviderRuntimeRegistry

from providers import (  # noqa: E402
    BaseProvider,
    CallPayload,
    OllamaProvider,
    ProviderConfig,
    ProviderErrorCode,
    ProviderRegistration,
    ProviderResponse,
)

from core.kernel.discovery.provider_discovery import (
    ProviderSelectionMetrics,
)


def _configured_provider():
    provider = OllamaProvider()

    provider._config = ProviderConfig(
        provider_id="ollama",
        settings={},
    )

    provider._client = MagicMock()

    return provider


def _chat_payload():
    return CallPayload(
        operation="chat",
        parameters={
            "model": "test-model",
            "messages": [
                {
                    "role": "user",
                    "content": "hello",
                }
            ],
            "options": {
                "timeout": 30,
            },
        },
    )


def test_execute_call_success():
    provider = _configured_provider()

    provider._client.chat.return_value = {
        "message": {
            "content": "ok",
        }
    }

    result = provider.execute_call(
        _chat_payload()
    )

    assert isinstance(
        result,
        ProviderResponse,
    )

    assert result.success is True

    assert result.data == {
        "message": {
            "content": "ok",
        }
    }

    assert result.error_code is None
    assert result.diagnostic is None

    provider._client.chat.assert_called_once_with(
        model="test-model",
        messages=[
            {
                "role": "user",
                "content": "hello",
            }
        ],
        options={
            "timeout": 30,
        },
    )


def test_connection_failure_normalizes_to_network_error():
    provider = _configured_provider()

    provider._client.chat.side_effect = ConnectionError(
        "connection refused"
    )

    result = provider.execute_call(
        _chat_payload()
    )

    assert result.success is False

    assert (
        result.error_code
        == ProviderErrorCode.NETWORK_ERROR.value
    )

    assert "connection refused" in result.diagnostic


def test_timeout_failure_normalizes_to_timeout_error():
    provider = _configured_provider()

    provider._client.chat.side_effect = TimeoutError(
        "request timed out"
    )

    result = provider.execute_call(
        _chat_payload()
    )

    assert result.success is False

    assert (
        result.error_code
        == ProviderErrorCode.TIMEOUT_ERROR.value
    )

    assert "timed out" in result.diagnostic


def test_generic_failure_normalizes_to_provider_error():
    provider = _configured_provider()

    provider._client.chat.side_effect = RuntimeError(
        "provider failed"
    )

    result = provider.execute_call(
        _chat_payload()
    )

    assert result.success is False

    assert (
        result.error_code
        == ProviderErrorCode.PROVIDER_ERROR.value
    )

    assert "provider failed" in result.diagnostic


def test_unconfigured_provider_returns_canonical_failure():
    provider = OllamaProvider()

    result = provider.execute_call(
        _chat_payload()
    )

    assert result.success is False

    assert (
        result.error_code
        == ProviderErrorCode.PROVIDER_ERROR.value
    )

    assert "not configured" in result.diagnostic.lower()


def test_liveness_success_uses_bounded_client():
    fake_client = MagicMock()

    fake_client.list.return_value = {
        "models": [],
    }

    with patch(
        "providers.ollama_provider.ollama.Client",
        return_value=fake_client,
    ) as client_class:

        provider = OllamaProvider()

        report = provider.check_liveness()

    assert report.provider_id == "ollama"
    assert report.alive is True
    assert report.latency_ms is not None
    assert report.latency_ms >= 0
    assert report.diagnostic is None

    client_class.assert_called_once_with(
        timeout=OllamaProvider.LIVENESS_TIMEOUT_SECONDS
    )

    fake_client.list.assert_called_once_with()


def test_liveness_failure_returns_inactive_report():
    fake_client = MagicMock()

    fake_client.list.side_effect = ConnectionError(
        "offline"
    )

    with patch(
        "providers.ollama_provider.ollama.Client",
        return_value=fake_client,
    ):

        provider = OllamaProvider()

        report = provider.check_liveness()

    assert report.provider_id == "ollama"
    assert report.alive is False
    assert report.latency_ms is not None
    assert report.latency_ms >= 0
    assert report.diagnostic is not None
    assert "offline" in report.diagnostic


def test_liveness_timeout_is_two_seconds():
    assert (
        OllamaProvider.LIVENESS_TIMEOUT_SECONDS
        == 2.0
    )


def test_safe_llm_call_success_compatibility():
    import core.llm_wrapper as wrapper

    success_response = ProviderResponse(
        success=True,
        data={
            "message": {
                "content": "  successful response  ",
            }
        },
    )

    fake_provider = MagicMock(spec=BaseProvider)
    fake_provider.configure.return_value = True
    fake_provider.execute_call.return_value = success_response
    fake_provider.check_liveness.return_value = MagicMock()

    runtime = ProviderRuntimeRegistry()

    runtime.register(
        registration=ProviderRegistration(
            provider_id="test-provider",
            supported_models=(),
            latency_bounds_ms={"max": 2000},
            parameter_schemas={"chat": {}},
        ),
        factory=lambda: fake_provider,
        config=ProviderConfig(
            provider_id="test-provider",
            settings={},
        ),
        metrics=ProviderSelectionMetrics(
            cost=0.0,
            success_rate=1.0,
            latency_ms=1.0,
        ),
    )

    result = wrapper.safe_llm_call(
        "test prompt",
        retries=3,
        provider_runtime=runtime,
    )

    assert result == "successful response"

    assert (
        fake_provider.execute_call.call_count
        == 1
    )


def test_safe_llm_call_preserves_retry_count():
    import core.llm_wrapper as wrapper

    failure_response = ProviderResponse(
        success=False,
        error_code=(
            ProviderErrorCode.PROVIDER_ERROR.value
        ),
        diagnostic="mock provider failure",
    )

    fake_provider = MagicMock(spec=BaseProvider)
    fake_provider.configure.return_value = True
    fake_provider.execute_call.return_value = (
        failure_response
    )
    fake_provider.check_liveness.return_value = MagicMock()

    runtime = ProviderRuntimeRegistry()

    runtime.register(
        registration=ProviderRegistration(
            provider_id="test-provider",
            supported_models=(),
            latency_bounds_ms={"max": 2000},
            parameter_schemas={"chat": {}},
        ),
        factory=lambda: fake_provider,
        config=ProviderConfig(
            provider_id="test-provider",
            settings={},
        ),
        metrics=ProviderSelectionMetrics(
            cost=0.0,
            success_rate=1.0,
            latency_ms=1.0,
        ),
    )

    with patch.object(
        wrapper.time,
        "sleep",
        return_value=None,
    ):
        try:
            wrapper.safe_llm_call(
                "retry-test",
                retries=3,
                provider_runtime=runtime,
            )

        except RuntimeError as exc:
            message = str(exc)

        else:
            raise AssertionError(
                "Expected safe_llm_call to fail."
            )

    assert (
        fake_provider.execute_call.call_count
        == 3
    )

    assert (
        "LLM failed after 3 attempts"
        in message
    )


def test_safe_llm_call_preserves_provider_diagnostic():
    import core.llm_wrapper as wrapper

    failure_response = ProviderResponse(
        success=False,
        error_code=(
            ProviderErrorCode.NETWORK_ERROR.value
        ),
        diagnostic="canonical network diagnostic",
    )

    fake_provider = MagicMock(spec=BaseProvider)
    fake_provider.configure.return_value = True
    fake_provider.execute_call.return_value = (
        failure_response
    )
    fake_provider.check_liveness.return_value = MagicMock()

    runtime = ProviderRuntimeRegistry()

    runtime.register(
        registration=ProviderRegistration(
            provider_id="test-provider",
            supported_models=(),
            latency_bounds_ms={"max": 2000},
            parameter_schemas={"chat": {}},
        ),
        factory=lambda: fake_provider,
        config=ProviderConfig(
            provider_id="test-provider",
            settings={},
        ),
        metrics=ProviderSelectionMetrics(
            cost=0.0,
            success_rate=1.0,
            latency_ms=1.0,
        ),
    )

    with patch.object(
        wrapper.time,
        "sleep",
        return_value=None,
    ):
        try:
            wrapper.safe_llm_call(
                "diagnostic-test",
                retries=2,
                provider_runtime=runtime,
            )

        except RuntimeError as exc:
            message = str(exc)

        else:
            raise AssertionError(
                "Expected safe_llm_call to fail."
            )

    assert (
        fake_provider.execute_call.call_count
        == 2
    )

    assert (
        "canonical network diagnostic"
        in message
    )

TESTS = [
    test_execute_call_success,
    test_connection_failure_normalizes_to_network_error,
    test_timeout_failure_normalizes_to_timeout_error,
    test_generic_failure_normalizes_to_provider_error,
    test_unconfigured_provider_returns_canonical_failure,
    test_liveness_success_uses_bounded_client,
    test_liveness_failure_returns_inactive_report,
    test_liveness_timeout_is_two_seconds,
    test_safe_llm_call_success_compatibility,
    test_safe_llm_call_preserves_retry_count,
    test_safe_llm_call_preserves_provider_diagnostic,
]


def main():
    passed = 0

    for test in TESTS:
        test()

        passed += 1

        print(
            f"PASS: {test.__name__}"
        )

    print()

    print(
        "IMP-011 provider liveness/failure "
        f"tests passed: {passed}/{len(TESTS)}"
    )


if __name__ == "__main__":
    main()
