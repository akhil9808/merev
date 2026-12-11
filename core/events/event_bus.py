"""
Backward-compatible EventBus import path.

IMP-013 relocates the canonical EventBus implementation to:

    core.kernel.events.event_bus

Existing consumers importing:

    core.events.event_bus

remain supported through this compatibility module.

New kernel code should import EventBus from the canonical
kernel namespace.
"""

from core.kernel.events.event_bus import EventBus

__all__ = ["EventBus"]
