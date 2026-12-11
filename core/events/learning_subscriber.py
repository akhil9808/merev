"""
Canonical learning event subscriber.

IMP-013 Step 2H integrates LearningEngine with the canonical
EventBus.

REFLECTION_COMPLETED events trigger capability-rating learning.

Execution remains owned by EventBus subscriber workers so that
retry, isolation, non-blocking publication, and dead-letter
handling remain centralized in the canonical event infrastructure.
"""

from __future__ import annotations

from typing import Any

from core.events.schemas import Event, EventType


class LearningEventSubscriber:
    """
    EventBus subscriber adapter for canonical learning execution.

    LearningEngine is injected rather than constructed internally.
    This preserves architecture boundaries and makes subscriber
    execution deterministic and testable.
    """

    def __init__(
        self,
        learning_engine: Any,
    ) -> None:
        if learning_engine is None:
            raise ValueError(
                "learning_engine is required"
            )

        self._learning_engine = learning_engine

    def handle(
        self,
        event: Event,
    ) -> Any:
        """
        Process one canonical event.

        Only REFLECTION_COMPLETED events trigger LearningEngine.

        The canonical reflection object is expected in the event
        payload under the ``reflection`` key.

        Exceptions are intentionally not swallowed. EventBus owns
        retry and DLQ behavior for subscriber delivery failures.
        """

        if not isinstance(
            event,
            Event,
        ):
            raise TypeError(
                "event must be an Event"
            )

        if (
            event.event_type
            is not EventType.REFLECTION_COMPLETED
        ):
            return None

        reflection = event.payload.get(
            "reflection"
        )

        if reflection is None:
            raise ValueError(
                "REFLECTION_COMPLETED event payload "
                "must contain 'reflection'"
            )

        return (
            self._learning_engine
            .update_capability_ratings(
                reflection
            )
        )

    def __call__(
        self,
        event: Event,
    ) -> Any:
        """
        Allow the subscriber instance itself to be registered
        directly as an EventBus callback.
        """

        return self.handle(
            event
        )


def create_learning_subscriber(
    learning_engine: Any,
) -> LearningEventSubscriber:
    """
    Create the canonical LearningEngine EventBus subscriber.
    """

    return LearningEventSubscriber(
        learning_engine=learning_engine,
    )


def register_learning_subscriber(
    event_bus: Any,
    learning_engine: Any,
) -> LearningEventSubscriber:
    """
    Register LearningEngine for REFLECTION_COMPLETED events.

    EventBus implementations may expose either a canonical
    subscribe(event_type, callback) interface or a topic-string
    equivalent. EventType inherits from str, so the canonical
    enum value remains transport agnostic.
    """

    if event_bus is None:
        raise ValueError(
            "event_bus is required"
        )

    subscriber = create_learning_subscriber(
        learning_engine
    )

    event_bus.subscribe(
        EventType.REFLECTION_COMPLETED.value,
        subscriber,
    )

    return subscriber