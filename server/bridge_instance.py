from server.event_bridge import (
    EventBridge
)

from core.kernel.bootstrap.bootstrap import boot

kernel = boot()

event_bus = kernel.container.get(
    "event_bus"
)

if event_bus is None:
    raise RuntimeError(
        "Canonical event_bus is unavailable "
        "from the canonical bootstrap container."
    )

bridge = EventBridge(
    event_bus=event_bus
)
