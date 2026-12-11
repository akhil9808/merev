"""
Canonical event infrastructure.

The public EventBus implementation is introduced separately.
"""

from core.events.schemas import Event, EventType

__all__ = [
    "Event",
    "EventType",
]
