"""
Persistent Dead Letter Queue for the canonical Nexora EventBus.

The DLQ is responsible only for durable storage and retrieval of events
that could not be delivered successfully.

It is transport-agnostic and contains no scheduling, planning, provider,
tool, or execution-engine responsibilities.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import traceback
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

from core.events.schemas import Event, EventType


DEFAULT_DLQ_DIRECTORY = Path("data") / "events" / "dlq"


class DeadLetterQueue:
    """
    Persistent local Dead Letter Queue.

    Each failed event is stored as an independent JSON document so that
    writes can be committed atomically without rewriting existing entries.
    """

    def __init__(
        self,
        storage_directory: str | Path = DEFAULT_DLQ_DIRECTORY,
    ) -> None:
        self._storage_directory = Path(storage_directory)
        self._lock = threading.RLock()

    @property
    def storage_directory(self) -> Path:
        """Return the configured DLQ storage directory."""

        return self._storage_directory

    def store(
        self,
        event: Event,
        subscriber: Any,
        error: BaseException,
    ) -> bool:
        """
        Persist a failed event with required failure metadata.

        The entry contains the canonical event plus:
        - target subscriber class name
        - failure timestamp
        - error stack trace
        """

        if not isinstance(event, Event):
            raise TypeError("event must be an Event instance")

        if not isinstance(error, BaseException):
            raise TypeError("error must be an exception instance")

        subscriber_class = self._subscriber_class_name(subscriber)
        failure_timestamp = datetime.now(timezone.utc).timestamp()
        error_stack_trace = self._format_error_stack_trace(error)

        entry = {
            "event": self._serialize_event(event),
            "failure_metadata": {
                "subscriber_class": subscriber_class,
                "failure_timestamp": failure_timestamp,
                "error_stack_trace": error_stack_trace,
            },
        }

        with self._lock:
            self._storage_directory.mkdir(
                parents=True,
                exist_ok=True,
            )

            target = (
                self._storage_directory
                / f"{event.event_id}.json"
            )

            self._atomic_write_json(
                target,
                entry,
            )

        return True

    def retrieve(self) -> list[Event]:
        """
        Retrieve all valid canonical events currently stored in the DLQ.

        Corrupt DLQ documents are isolated and skipped rather than causing
        retrieval of healthy entries to fail.
        """

        with self._lock:
            if not self._storage_directory.exists():
                return []

            events: list[Event] = []

            for path in sorted(
                self._storage_directory.glob("*.json")
            ):
                try:
                    raw = json.loads(
                        path.read_text(encoding="utf-8")
                    )

                    event_data = raw["event"]

                    events.append(
                        self._deserialize_event(event_data)
                    )

                except (
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                ):
                    continue

            return events

    def _atomic_write_json(
        self,
        target: Path,
        entry: dict[str, Any],
    ) -> None:
        """
        Write one DLQ entry atomically.

        Data is first written and flushed to a temporary file in the same
        directory, then atomically replaced into the final destination.
        """

        temp_path: Path | None = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self._storage_directory,
                prefix=f".{target.stem}.",
                suffix=".tmp",
                delete=False,
            ) as temp_file:

                json.dump(
                    entry,
                    temp_file,
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                )

                temp_file.flush()
                os.fsync(temp_file.fileno())

                temp_path = Path(temp_file.name)

            os.replace(
                temp_path,
                target,
            )

        finally:
            if (
                temp_path is not None
                and temp_path.exists()
            ):
                temp_path.unlink()

    @staticmethod
    def _serialize_event(
        event: Event,
    ) -> dict[str, Any]:
        """Convert a canonical Event into JSON-compatible data."""

        data = asdict(event)

        data["event_id"] = str(event.event_id)
        data["event_type"] = event.event_type.value
        data["task_id"] = str(event.task_id)
        data["session_id"] = str(event.session_id)
        data["correlation_id"] = str(
            event.correlation_id
        )
        data["causation_id"] = str(
            event.causation_id
        )

        data["payload"] = dict(event.payload)
        data["metadata"] = dict(event.metadata)

        return data

    @staticmethod
    def _deserialize_event(
        data: dict[str, Any],
    ) -> Event:
        """Reconstruct a canonical Event from persisted JSON data."""

        return Event(
            event_id=UUID(data["event_id"]),
            event_type=EventType(
                data["event_type"]
            ),
            timestamp=float(
                data["timestamp"]
            ),
            task_id=UUID(
                data["task_id"]
            ),
            session_id=UUID(
                data["session_id"]
            ),
            producer=str(
                data["producer"]
            ),
            payload=dict(
                data["payload"]
            ),
            metadata=dict(
                data["metadata"]
            ),
            correlation_id=UUID(
                data["correlation_id"]
            ),
            causation_id=UUID(
                data["causation_id"]
            ),
        )

    @staticmethod
    def _subscriber_class_name(
        subscriber: Any,
    ) -> str:
        """Return the target subscriber class name."""

        if isinstance(subscriber, type):
            return subscriber.__name__

        return subscriber.__class__.__name__

    @staticmethod
    def _format_error_stack_trace(
        error: BaseException,
    ) -> str:
        """Return stack trace metadata for the delivery failure."""

        formatted = "".join(
            traceback.format_exception(
                type(error),
                error,
                error.__traceback__,
            )
        )

        return formatted