"""
Local OpenAI-compatible inference provider adapter for the canonical provider boundary.

Phase 4.5 Deliverable:
Enables MEREV to connect to local OpenAI-compatible backends such as llama.cpp server,
LM Studio, LocalAI, vLLM, or custom local runners.

Strict Privacy Boundary:
Enforces that endpoints must be strictly local (loopback / private LAN).
Remote AI cloud endpoints are strictly rejected at the provider boundary.
"""

from __future__ import annotations

import json
import time
from typing import Any, Mapping
import urllib.request
import urllib.error

from core.local_intelligence.privacy_boundary import (
    validate_local_endpoint,
    build_safe_local_opener,
    ProhibitedRemoteInferenceError,
)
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


class LocalOpenAIProvider(BaseProvider):
    """
    Concrete provider adapter for local OpenAI-compatible HTTP endpoints.
    """

    PROVIDER_ID = "local_openai"
    LIVENESS_TIMEOUT_SECONDS = 2.0
    DEFAULT_ENDPOINT = "http://127.0.0.1:8080/v1"

    def __init__(self) -> None:
        self._config: ProviderConfig | None = None
        self._endpoint: str = self.DEFAULT_ENDPOINT
        self._timeout: float = 15.0

    @classmethod
    def _failure_response(
        cls,
        exc: BaseException,
        code: ProviderErrorCode,
    ) -> ProviderResponse:
        error = normalize_provider_exception(exc, code=code)
        return provider_error_response(error)

    def configure(self, config: ProviderConfig) -> bool:
        """
        Configure the local OpenAI-compatible provider.
        Validates that the target endpoint is strictly local.
        """
        if not isinstance(config, ProviderConfig):
            raise TypeError("config must be a ProviderConfig.")

        self._config = config
        settings = dict(config.settings)

        endpoint = (
            settings.get("endpoint")
            or settings.get("base_url")
            or settings.get("host")
            or self.DEFAULT_ENDPOINT
        )

        self._endpoint = endpoint.rstrip("/")
        self._timeout = float(settings.get("timeout", 15.0))
        self._allow_private_lan = bool(settings.get("allow_private_lan", False))

        # Enforce local-only architectural invariant
        validate_local_endpoint(endpoint, allow_private_lan=self._allow_private_lan)

        return True

    def execute_call(self, payload: CallPayload) -> ProviderResponse:
        """
        Execute one chat completion against the local OpenAI-compatible endpoint.
        """
        if not isinstance(payload, CallPayload):
            raise TypeError("payload must be a CallPayload.")

        if self._config is None:
            return self._failure_response(
                RuntimeError("LocalOpenAIProvider is not configured."),
                ProviderErrorCode.PROVIDER_ERROR,
            )

        operation = payload.operation
        if operation != "chat":
            return self._failure_response(
                ValueError(f"Unsupported operation for LocalOpenAIProvider: {operation}"),
                ProviderErrorCode.PROVIDER_ERROR,
            )

        params = dict(payload.parameters)
        model = params.get("model")
        messages = params.get("messages")

        if not model:
            return self._failure_response(
                ValueError("Chat completion requires 'model'."),
                ProviderErrorCode.PROVIDER_ERROR,
            )

        if not isinstance(messages, list):
            return self._failure_response(
                ValueError("Chat completion requires 'messages' as a list."),
                ProviderErrorCode.PROVIDER_ERROR,
            )

        # Re-verify local endpoint invariant before sending network traffic
        validate_local_endpoint(self._endpoint, allow_private_lan=getattr(self, "_allow_private_lan", False))

        url = f"{self._endpoint}/chat/completions"
        options = params.get("options", {})
        timeout = float(options.get("timeout", self._timeout))

        body = {
            "model": model,
            "messages": messages,
            "stream": False,
        }
        if "temperature" in options:
            body["temperature"] = options["temperature"]
        if "max_tokens" in options:
            body["max_tokens"] = options["max_tokens"]

        try:
            req_data = json.dumps(body).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=req_data,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": "MEREV-LocalOpenAI/1.0",
                },
                method="POST",
            )

            opener = build_safe_local_opener(allow_private_lan=getattr(self, "_allow_private_lan", False))
            with opener.open(req, timeout=timeout) as response:
                status_code = response.status
                if status_code != 200:
                    return self._failure_response(
                        RuntimeError(f"HTTP {status_code} from local endpoint: {url}"),
                        ProviderErrorCode.PROVIDER_ERROR,
                    )

                raw = json.loads(response.read().decode("utf-8"))
                choices = raw.get("choices", [])
                if not choices:
                    return self._failure_response(
                        ValueError("Local endpoint returned no choices in response."),
                        ProviderErrorCode.PROVIDER_ERROR,
                    )

                message = choices[0].get("message", {})
                content = message.get("content", "")
                return ProviderResponse(
                    success=True,
                    data={"content": content.strip() if content else ""},
                )

        except urllib.error.HTTPError as exc:
            return self._failure_response(exc, ProviderErrorCode.PROVIDER_ERROR)
        except urllib.error.URLError as exc:
            err_str = str(exc.reason).lower()
            code = ProviderErrorCode.TIMEOUT_ERROR if "timed out" in err_str else ProviderErrorCode.NETWORK_ERROR
            return self._failure_response(exc, code)
        except TimeoutError as exc:
            return self._failure_response(exc, ProviderErrorCode.TIMEOUT_ERROR)
        except Exception as exc:
            return self._failure_response(exc, ProviderErrorCode.PROVIDER_ERROR)

    def check_liveness(self) -> LivenessReport:
        """
        Perform a bounded liveness check against the local models endpoint.
        """
        started = time.perf_counter()

        if self._config is None:
            return LivenessReport(
                provider_id=self.PROVIDER_ID,
                alive=False,
                latency_ms=0.0,
                diagnostic="LocalOpenAIProvider is not configured.",
            )

        validate_local_endpoint(self._endpoint, allow_private_lan=getattr(self, "_allow_private_lan", False))
        url = f"{self._endpoint}/models"

        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "MEREV-Liveness/1.0"},
                method="GET",
            )
            opener = build_safe_local_opener(allow_private_lan=getattr(self, "_allow_private_lan", False))
            with opener.open(req, timeout=self.LIVENESS_TIMEOUT_SECONDS) as response:
                latency_ms = (time.perf_counter() - started) * 1000.0
                if response.status == 200:
                    return LivenessReport(
                        provider_id=self.PROVIDER_ID,
                        alive=True,
                        latency_ms=latency_ms,
                    )
                return LivenessReport(
                    provider_id=self.PROVIDER_ID,
                    alive=False,
                    latency_ms=latency_ms,
                    diagnostic=f"HTTP {response.status} from {url}",
                )
        except Exception as exc:
            latency_ms = (time.perf_counter() - started) * 1000.0
            return LivenessReport(
                provider_id=self.PROVIDER_ID,
                alive=False,
                latency_ms=latency_ms,
                diagnostic=f"Local endpoint unreachable: {exc}",
            )


__all__ = ["LocalOpenAIProvider"]
