"""
Concrete Ollama provider adapter for the canonical provider boundary.

This module translates Ollama/client failures into the ARCH-004
canonical provider error taxonomy before they cross the provider
abstraction boundary.

It intentionally contains no planning, routing, discovery, kernel,
tool, or memory logic.
"""

from __future__ import annotations

import time
from typing import Any

import ollama
from core.local_intelligence.privacy_boundary import validate_local_endpoint

from .base_provider import (
    BaseProvider,
    CallPayload,
    LivenessReport,
    ProviderConfig,
    ProviderErrorCode,
    ProviderResponse,
    normalize_provider_exception,
    provider_error_response,
)


class OllamaProvider(BaseProvider):
    """
    Concrete provider adapter for a local or remote Ollama endpoint.
    """

    PROVIDER_ID = "ollama"
    LIVENESS_TIMEOUT_SECONDS = 5.0

    def __init__(
        self,
    ) -> None:
        self._config: ProviderConfig | None = None
        self._client: Any = None

    def configure(
        self,
        config: ProviderConfig,
    ) -> bool:
        """
        Configure the Ollama client from canonical provider config.
        """

        if not isinstance(
            config,
            ProviderConfig,
        ):
            raise TypeError(
                "config must be a ProviderConfig."
            )

        self._config = config

        config_data = self._extract_config_data(
            config
        )

        host = (
            config_data.get("host")
            or config_data.get("base_url")
        )

        timeout = float(config_data.get("timeout", 120.0))
        client_kwargs = {
            "timeout": timeout,
        }
        allow_private_lan = bool(config_data.get("allow_private_lan", False))
        if host:
            validate_local_endpoint(host, allow_private_lan=allow_private_lan)
            client_kwargs["host"] = host

        self._client = ollama.Client(
            **client_kwargs
        )

        return True

    def execute_call(
        self,
        payload: CallPayload,
    ) -> ProviderResponse:
        """
        Execute one Ollama call and normalize all failures.
        """

        if not isinstance(
            payload,
            CallPayload,
        ):
            raise TypeError(
                "payload must be a CallPayload."
            )

        if self._client is None:
            return self._failure_response(
                RuntimeError(
                    "OllamaProvider is not configured."
                ),
                ProviderErrorCode.PROVIDER_ERROR,
            )

        try:
            request = dict(
                payload.parameters
            )

            operation = payload.operation

            if operation != "chat":
                return self._failure_response(
                    ValueError(
                        "Unsupported Ollama operation: "
                        f"{operation}"
                    ),
                    ProviderErrorCode.PROVIDER_ERROR,
                )

            model = request.get("model")
            messages = request.get("messages")

            if not model:
                return self._failure_response(
                    ValueError(
                        "Ollama chat request requires model."
                    ),
                    ProviderErrorCode.PROVIDER_ERROR,
                )

            if not isinstance(
                messages,
                list,
            ):
                return self._failure_response(
                    ValueError(
                        "Ollama chat request requires "
                        "messages as a list."
                    ),
                    ProviderErrorCode.PROVIDER_ERROR,
                )

            # Enforce Stage B readiness gate before loading/invoking local Ollama model
            from core.local_intelligence.stage_b_gate import evaluate_stage_b_gate
            from core.runtime.resource_lifecycle import get_lifecycle_registry

            ctrl = get_lifecycle_registry().get_budget_controller()
            if ctrl is not None and callable(getattr(ctrl, "evaluate_stage_b", None)):
                stage_b = ctrl.evaluate_stage_b()
            else:
                stage_b = evaluate_stage_b_gate()
            if not stage_b.ready:
                return self._failure_response(
                    RuntimeError(stage_b.reason),
                    ProviderErrorCode.PROVIDER_ERROR,
                )

            # Extract keep_alive and resolve hardware-aware GPU/CPU options
            from core.assistant.local_model_manager import resolve_ollama_runtime_options

            raw_options = request.get("options") or {}
            keep_alive = request.get("keep_alive")
            if keep_alive is None and isinstance(raw_options, dict):
                keep_alive = raw_options.get("keep_alive")

            resolved = resolve_ollama_runtime_options(
                model=model,
                keep_alive=keep_alive,
            )
            if keep_alive is None:
                keep_alive = resolved["keep_alive"]

            filtered_options: dict[str, Any] = dict(resolved["options"])
            if isinstance(raw_options, dict):
                for k, v in raw_options.items():
                    if k not in ("timeout", "keep_alive"):
                        filtered_options[k] = v

            kwargs = {
                "model": model,
                "messages": messages,
                "options": filtered_options,
                "keep_alive": keep_alive,
            }

            response = self._client.chat(
                **kwargs
            )

            content = self._extract_chat_content(
                response
            )

            return ProviderResponse(
                success=True,
                data={
                    "content": content,
                },
            )

        except Exception as exc:
            return self._failure_response(
                exc,
                self._map_exception(
                    exc
                ),
            )

    def check_liveness(
        self,
    ) -> LivenessReport:
        """
        Perform a bounded Ollama liveness check.

        A dedicated client is created with the canonical IMP-011
        maximum timeout of two seconds so health checks cannot inherit
        an unbounded execution-call timeout.
        """

        started = time.perf_counter()

        try:
            config_data = self._extract_config_data(
                self._config
            )

            host = (
                config_data.get("host")
                or config_data.get("base_url")
            )

            client_kwargs = {
                "timeout": self.LIVENESS_TIMEOUT_SECONDS,
            }

            if host:
                client_kwargs["host"] = host

            client = ollama.Client(
                **client_kwargs
            )

            client.list()

            latency_ms = (
                time.perf_counter()
                - started
            ) * 1000.0

            return self._build_liveness_report(
                active=True,
                latency_ms=latency_ms,
                diagnostic=None,
            )

        except Exception as exc:
            latency_ms = (
                time.perf_counter()
                - started
            ) * 1000.0

            error = normalize_provider_exception(
                exc,
                code=self._map_exception(
                    exc
                ),
            )

            return self._build_liveness_report(
                active=False,
                latency_ms=latency_ms,
                diagnostic=error.diagnostic,
            )

    @staticmethod
    def _map_exception(
        exc: BaseException,
    ) -> ProviderErrorCode:
        """
        Map concrete client/network exceptions to ARCH-004 codes.

        Mapping is deliberately conservative:
        - timeout-like failures -> TimeoutError
        - connection/network-like failures -> NetworkError
        - all remaining provider/client failures -> ProviderError

        Concrete exception names are inspected because Ollama client
        versions may wrap HTTPX transport failures differently.
        """

        if isinstance(
            exc,
            TimeoutError,
        ):
            return ProviderErrorCode.TIMEOUT_ERROR

        if isinstance(
            exc,
            ConnectionError,
        ):
            return ProviderErrorCode.NETWORK_ERROR

        exception_type = type(
            exc
        )

        type_name = (
            exception_type.__name__.lower()
        )

        module_name = (
            exception_type.__module__.lower()
        )

        text = str(
            exc
        ).lower()

        timeout_signals = (
            "timeout",
            "timed out",
            "readtimeout",
            "connecttimeout",
            "pooltimeout",
            "writetimeout",
        )

        if (
            any(
                signal in type_name
                for signal in timeout_signals
            )
            or any(
                signal in text
                for signal in timeout_signals
            )
        ):
            return ProviderErrorCode.TIMEOUT_ERROR

        network_signals = (
            "connection",
            "connecterror",
            "network",
            "connection refused",
            "connection reset",
            "connection aborted",
            "name or service not known",
            "temporary failure in name resolution",
        )

        if (
            any(
                signal in type_name
                for signal in network_signals
            )
            or any(
                signal in text
                for signal in network_signals
            )
            or module_name.startswith(
                "httpx"
            )
            or module_name.startswith(
                "httpcore"
            )
        ):
            return ProviderErrorCode.NETWORK_ERROR

        return ProviderErrorCode.PROVIDER_ERROR

    @staticmethod
    def _extract_chat_content(
        response: Any,
    ) -> str:
        """
        Normalize an Ollama chat response into the canonical provider
        result shape.

        Ollama-specific response parsing must remain inside this adapter.
        """

        if isinstance(
            response,
            dict,
        ):
            message = response.get(
                "message"
            )

            if isinstance(
                message,
                dict,
            ):
                content = message.get(
                    "content"
                )

                if isinstance(
                    content,
                    str,
                ):
                    return content

        message = getattr(
            response,
            "message",
            None,
        )

        if message is not None:
            content = getattr(
                message,
                "content",
                None,
            )

            if isinstance(
                content,
                str,
            ):
                return content

        raise ValueError(
            "Ollama chat response did not contain message content."
        )


    @classmethod
    def _failure_response(
        cls,
        exc: BaseException,
        code: ProviderErrorCode,
    ) -> ProviderResponse:
        error = normalize_provider_exception(
            exc,
            code=code,
        )

        return provider_error_response(
            error
        )

    @staticmethod
    def _extract_config_data(
        config: ProviderConfig | None,
    ) -> dict[str, Any]:
        """
        Extract configuration from the canonical ProviderConfig
        settings mapping.
        """

        if config is None:
            return {}

        return dict(
            config.settings
        )

    @staticmethod
    def _build_liveness_report(
        *,
        active: bool,
        latency_ms: float,
        diagnostic: str | None,
    ) -> LivenessReport:
        """
        Build the exact canonical LivenessReport contract.
        """

        return LivenessReport(
            provider_id=OllamaProvider.PROVIDER_ID,
            alive=active,
            latency_ms=latency_ms,
            diagnostic=diagnostic,
        )



__all__ = [
    "OllamaProvider",
]
