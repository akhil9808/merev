from __future__ import annotations

from typing import Any

from core.events.schemas import Event, EventType


class ExecutionMemorySubscriber:
    """
    Canonical execution -> MemoryHub feedback adapter.

    Execution remains owned by the canonical execution path.
    This component consumes terminal task events and records a
    compact execution outcome into the canonical MemoryHub.

    This component does not:
      - execute tasks
      - authorize tools
      - publish events
      - construct MemoryHub
      - own a second persistence system
    """

    SUPPORTED_EVENT_TYPES = frozenset(
        {
            EventType.TASK_COMPLETED,
            EventType.TASK_FAILED,
        }
    )

    def __init__(
        self,
        event_bus: Any,
        memory_hub: Any,
    ) -> None:
        if event_bus is None:
            raise ValueError(
                "Canonical event_bus is required for "
                "ExecutionMemorySubscriber."
            )

        if memory_hub is None:
            raise ValueError(
                "Canonical memory_hub is required for "
                "ExecutionMemorySubscriber."
            )

        self._event_bus = event_bus
        self._memory_hub = memory_hub
        self._registered = False
        self._seen_event_ids: set[str] = set()

    def register(self) -> bool:
        if self._registered:
            return True

        completed = self._event_bus.subscribe(
            "task.complete",
            self.handle_event,
        )

        failed = self._event_bus.subscribe(
            "task.fail",
            self.handle_event,
        )

        if not (completed and failed):
            if completed:
                self._event_bus.unsubscribe(
                    "task.complete",
                    self.handle_event,
                )

            if failed:
                self._event_bus.unsubscribe(
                    "task.fail",
                    self.handle_event,
                )

            return False

        self._registered = True
        return True

    def unregister(self) -> bool:
        if not self._registered:
            return True

        completed = self._event_bus.unsubscribe(
            "task.complete",
            self.handle_event,
        )

        failed = self._event_bus.unsubscribe(
            "task.fail",
            self.handle_event,
        )

        if completed and failed:
            self._registered = False
            return True

        return False

    @staticmethod
    def _event_id(event: Event) -> str:
        return str(event.event_id)

    @staticmethod
    def _task_id(event: Event) -> str:
        return str(event.task_id)

    @staticmethod
    def _session_id(event: Event) -> str:
        return str(event.session_id)

    def _build_memory_text(
        self,
        event: Event,
    ) -> str:
        payload = dict(event.payload)

        failed = (
            event.event_type
            is EventType.TASK_FAILED
        )

        outcome = (
            "failed"
            if failed
            else "completed"
        )

        task_name = (
            payload.get("task_name")
            or payload.get("task")
            or "Runtime task"
        )

        output = payload.get(
            "output",
            "",
        )

        execution_succeeded = payload.get(
            "execution_succeeded"
        )

        completion_verified = payload.get(
            "completion_verified"
        )

        completion_outcome = payload.get(
            "completion_outcome"
        )

        lines = [
            "Execution outcome:",
            f"Task: {task_name}",
            f"Outcome: {outcome}",
        ]

        if execution_succeeded is not None:
            lines.append(
                "Execution succeeded: "
                f"{bool(execution_succeeded)}"
            )

        if completion_verified is not None:
            lines.append(
                "Completion verified: "
                f"{bool(completion_verified)}"
            )

        if completion_outcome:
            lines.append(
                "Completion outcome: "
                f"{completion_outcome}"
            )

        if output is not None and str(output).strip():
            lines.append(
                f"Result: {str(output)}"
            )

        return "\n".join(lines)

    def handle_event(
        self,
        event: Event,
    ) -> None:
        if event.event_type not in (
            self.SUPPORTED_EVENT_TYPES
        ):
            return

        event_id = self._event_id(event)

        if event_id in self._seen_event_ids:
            return

        memory_text = self._build_memory_text(
            event
        )

        payload = dict(event.payload)

        metadata = {
            "memory_type": "execution_outcome",
            "source": "ExecutionMemorySubscriber",
            "event_id": event_id,
            "event_type": event.event_type.value,
            "task_id": self._task_id(event),
            "session_id": self._session_id(event),
            "correlation_id": str(
                event.correlation_id
            ),
            "causation_id": str(
                event.causation_id
            ),
            "producer": event.producer,
            "execution_succeeded": payload.get(
                "execution_succeeded"
            ),
            "completion_verified": payload.get(
                "completion_verified"
            ),
            "completion_outcome": payload.get(
                "completion_outcome"
            ),
        }

        result = self._memory_hub.store(
            memory_text,
            metadata,
        )

        if result is False:
            raise RuntimeError(
                "Canonical MemoryHub rejected "
                "execution outcome memory write."
            )

        self._seen_event_ids.add(event_id)