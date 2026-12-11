"""
Canonical EventBus integration for retrospective reflection.

IMP-013 requires TASK_COMPLETED and TASK_FAILED events to trigger
ReflectionEngine evaluation asynchronously through EventBus delivery.

This adapter contains integration logic only. It does not implement
reflection, scheduling, persistence, or provider execution.
"""

from __future__ import annotations

from typing import Any

from core.events.event_bus import EventBus
from core.events.schemas import Event, EventType


class ReflectionEventSubscriber:
    """Connect canonical task terminal events to ReflectionEngine."""

    SUPPORTED_EVENT_TYPES = frozenset(
        {
            EventType.TASK_COMPLETED,
            EventType.TASK_FAILED,
        }
    )

    def __init__(
        self,
        event_bus: EventBus,
        reflection_engine: Any,
    ) -> None:
        self._event_bus = event_bus
        self._reflection_engine = reflection_engine
        self._registered = False

    def register(self) -> bool:
        """Subscribe reflection handling to terminal task topics."""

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

        if not completed or not failed:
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
        """Remove terminal task subscriptions."""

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

    def handle_event(
        self,
        event: Event,
    ) -> None:
        """Forward supported terminal task events for reflection."""

        if event.event_type not in self.SUPPORTED_EVENT_TYPES:
            return

        self._reflection_engine.reflect(
            event
        )