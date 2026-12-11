"""Canonical structured logging for IMP-015."""

from __future__ import annotations

import json
import re
import sys
import time
from dataclasses import dataclass, field
from threading import Lock
from typing import Any, Mapping


_SENSITIVE_KEY_RE = re.compile(
    r"(password|passwd|secret|token|authorization|api[_-]?key|credential)",
    re.IGNORECASE,
)

_EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)

_REDACTED = "[REDACTED]"


def _sanitize(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            str(key): (
                _REDACTED
                if _SENSITIVE_KEY_RE.search(str(key))
                else _sanitize(item)
            )
            for key, item in value.items()
        }

    if isinstance(value, list):
        return [_sanitize(item) for item in value]

    if isinstance(value, tuple):
        return [_sanitize(item) for item in value]

    if isinstance(value, str):
        return _EMAIL_RE.sub(_REDACTED, value)

    return value


@dataclass(frozen=True)
class LogRecord:
    timestamp: float
    log_level: str
    message: str
    module_name: str
    trace_id: str | None
    task_id: str | None
    correlation_id: str | None
    payload: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "log_level": self.log_level,
            "message": self.message,
            "module_name": self.module_name,
            "trace_id": self.trace_id,
            "task_id": self.task_id,
            "correlation_id": self.correlation_id,
            "payload": _sanitize(self.payload),
        }


class Logger:
    """Emit single-line JSON records to stdout."""

    def __init__(self, module_name: str, stream=None) -> None:
        self.module_name = module_name
        self.stream = stream if stream is not None else sys.stdout
        self._lock = Lock()

    def _emit(
        self,
        *,
        level: str,
        message: str,
        trace_id: str | None = None,
        task_id: str | None = None,
        correlation_id: str | None = None,
        payload: Mapping[str, Any] | None = None,
    ) -> None:
        record = LogRecord(
            timestamp=time.time(),
            log_level=level,
            message=message,
            module_name=self.module_name,
            trace_id=trace_id,
            task_id=task_id,
            correlation_id=correlation_id,
            payload=payload or {},
        )

        serialized = json.dumps(
            record.to_dict(),
            sort_keys=True,
            ensure_ascii=False,
        )

        with self._lock:
            self.stream.write(serialized + "\n")
            self.stream.flush()

    def log_info(
        self,
        message: str,
        context: Mapping[str, Any],
    ) -> None:
        self._emit(
            level="INFO",
            message=message,
            trace_id=context.get("trace_id"),
            task_id=context.get("task_id"),
            correlation_id=context.get("correlation_id"),
            payload=context,
        )

    def log_error(
        self,
        message: str,
        error_code: str,
        trace: Mapping[str, Any],
    ) -> None:
        payload = dict(trace)
        payload["error_code"] = error_code

        self._emit(
            level="ERROR",
            message=message,
            trace_id=trace.get("trace_id"),
            task_id=trace.get("task_id"),
            correlation_id=trace.get("correlation_id"),
            payload=payload,
        )
