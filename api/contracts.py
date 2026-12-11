"""
Canonical API gateway contracts for IMP-012.

These contracts define the normalized request and response
structures used at the Nexora network boundary.

They are intentionally transport-agnostic and contain no
FastAPI, kernel, provider, tool, or memory dependencies.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from types import MappingProxyType
from typing import Any, Mapping


class APIStatus(str, Enum):
    """Canonical API execution status."""

    COMPLETED = "Completed"
    VERIFIED = "Verified"
    FAILED = "Failed"
    PENDING = "Pending"


@dataclass(frozen=True)
class CanonicalAPIRequest:
    """
    Normalized request accepted by the canonical API gateway.

    All external transport formats must be converted into this
    structure before the request crosses into the kernel boundary.
    """

    query_string: str
    session_id: str
    client_metadata: Mapping[str, Any]
    request_timestamp: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.query_string, str):
            raise TypeError("query_string must be a string")

        if not self.query_string.strip():
            raise ValueError("query_string must not be empty")

        if not isinstance(self.session_id, str):
            raise TypeError("session_id must be a string")

        if not self.session_id.strip():
            raise ValueError("session_id must not be empty")

        if not isinstance(self.client_metadata, Mapping):
            raise TypeError("client_metadata must be a mapping")

        if not isinstance(self.request_timestamp, datetime):
            raise TypeError(
                "request_timestamp must be a datetime instance"
            )

        object.__setattr__(
            self,
            "client_metadata",
            MappingProxyType(
                dict(self.client_metadata)
            ),
        )


@dataclass(frozen=True)
class CanonicalAPIResponse:
    """
    Canonical response returned through the API gateway.

    Transport-specific serializers may convert this structure to
    JSON, SSE, or WebSocket payloads without changing its semantics.
    """

    task_id: str
    status: APIStatus
    result_payload: Any
    response_timestamp: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.task_id, str):
            raise TypeError("task_id must be a string")

        if not self.task_id.strip():
            raise ValueError("task_id must not be empty")

        if not isinstance(self.status, APIStatus):
            raise TypeError(
                "status must be an APIStatus instance"
            )

        if not isinstance(self.response_timestamp, datetime):
            raise TypeError(
                "response_timestamp must be a datetime instance"
            )
