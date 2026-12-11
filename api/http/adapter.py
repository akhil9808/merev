"""
Canonical HTTP transport adapter for IMP-012.

This module is intentionally framework-independent.

Responsibilities:
- validate an HTTP-style request payload
- normalize it into CanonicalAPIRequest
- execute it through the published KernelInterface
- serialize CanonicalAPIResponse into a JSON-safe dictionary

This module must not construct or depend directly on runtime
subsystems, providers, tools, memory implementations, or FastAPI.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping

from api.contracts import (
    CanonicalAPIRequest,
    CanonicalAPIResponse,
)
from core.kernel.kernel_interface import KernelInterface


class HTTPAdapter:
    """
    Framework-independent adapter for the canonical Nexora API.

    The published KernelInterface is injected by the composition
    root. HTTPAdapter performs transport normalization only.
    """

    def __init__(
        self,
        kernel_interface: KernelInterface,
    ) -> None:
        if not isinstance(
            kernel_interface,
            KernelInterface,
        ):
            raise TypeError(
                "kernel_interface must be KernelInterface."
            )

        self._kernel_interface = kernel_interface

    def handle(
        self,
        payload: Mapping[str, Any],
    ) -> dict[str, Any]:
        """
        Normalize one HTTP-style payload and execute it.

        Expected payload fields:
        - query_string
        - session_id
        - client_metadata (optional)
        """

        if not isinstance(payload, Mapping):
            raise TypeError(
                "payload must be a mapping."
            )

        request = CanonicalAPIRequest(
            query_string=payload.get(
                "query_string",
                "",
            ),
            session_id=payload.get(
                "session_id",
                "",
            ),
            client_metadata=payload.get(
                "client_metadata",
                {},
            ),
            request_timestamp=datetime.now(
                timezone.utc
            ),
        )

        response = self._kernel_interface.execute(
            request
        )

        if not isinstance(
            response,
            CanonicalAPIResponse,
        ):
            raise TypeError(
                "KernelInterface.execute() must return "
                "CanonicalAPIResponse."
            )

        return self._serialize_response(
            response
        )

    @staticmethod
    def _serialize_response(
        response: CanonicalAPIResponse,
    ) -> dict[str, Any]:
        status = response.status

        if isinstance(status, Enum):
            status = status.value

        return {
            "task_id": response.task_id,
            "status": status,
            "result_payload": response.result_payload,
            "response_timestamp":
                response.response_timestamp.isoformat(),
        }
