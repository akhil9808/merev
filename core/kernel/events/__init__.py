"""
Canonical kernel event infrastructure.

IMP-013 establishes the EventBus implementation under the
kernel namespace while legacy imports remain available through
core.events.event_bus.
"""

from .event_bus import EventBus

__all__ = ["EventBus"]
