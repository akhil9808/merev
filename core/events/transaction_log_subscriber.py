"""
Canonical EventBus transaction-log subscriber.

NAOA-NEXT-12F-1

This subscriber intentionally performs no business processing.

The canonical EventBus records a successfully delivered canonical
event in its transaction log after subscriber delivery. Registering
this subscriber therefore establishes an explicit persistence
consumer without introducing another EventBus or persistence path.
"""

from __future__ import annotations

from core.events.schemas import Event


class TransactionLogSubscriber:
    """Canonical no-op subscriber used to activate event-log delivery."""

    def __call__(
        self,
        event: Event,
    ) -> None:
        """Accept a canonical event successfully.

        EventBus owns transaction-log persistence. This subscriber
        deliberately performs no additional persistence.
        """

        if not isinstance(event, Event):
            raise TypeError(
                "TransactionLogSubscriber requires an Event."
            )

        return None
