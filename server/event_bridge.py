import asyncio
import time

from core.kernel.events.event_bus import (
    EventBus
)

from core.events.schemas import (
    Event,
    EventType,
)


from core.observability.serialization import (
    safe_serialize
)


class EventBridge:

    def __init__(
        self,
        event_bus: EventBus,
    ):

        self.core_clients = set()

        self.observatory_clients = set()

        self.sequence = 0

        self._event_loop = None

        if not isinstance(
            event_bus,
            EventBus,
        ):
            raise TypeError(
                "EventBridge requires the canonical EventBus."
            )

        self.event_bus = event_bus

        self._register()

    # ---------------------------------------------------------
    # REGISTER
    # ---------------------------------------------------------

    # ---------------------------------------------------------
    # ASYNCIO LOOP BOUNDARY
    # ---------------------------------------------------------

    def bind_loop(
        self,
        loop,
    ):
        """Bind the server-owned asyncio event loop."""

        if loop is None:
            raise ValueError(
                "EventBridge requires a valid asyncio event loop."
            )

        self._event_loop = loop

    def _register(self):

        topics = [
            "task.start",
            "task.complete",
            "task.fail",
        ]

        for topic in topics:

            self.event_bus.subscribe(
                topic,
                self._build_handler()
            )

    # ---------------------------------------------------------
    # HANDLER
    # ---------------------------------------------------------

    def _build_handler(self):

        def handler(
            event: Event,
        ):

            event_name = {
                EventType.TASK_STARTED: "runtime_started",
                EventType.TASK_COMPLETED: "runtime_completed",
                EventType.TASK_FAILED: "runtime_failed",
            }.get(
                event.event_type
            )

            if event_name is None:
                return

            if self._event_loop is None:
                return

            asyncio.run_coroutine_threadsafe(
                self.broadcast(
                    event_name,
                    event.payload,
                ),
                self._event_loop,
            )

        return handler

    # ---------------------------------------------------------
    # BROADCAST
    # ---------------------------------------------------------

    async def broadcast(
        self,
        event_name,
        payload,
    ):

        self.sequence += 1

        message = {
            "event": event_name,
            "payload": safe_serialize(
                payload
            ),
            "timestamp": time.time(),
            "sequence": self.sequence,
        }

        disconnected = []

        for client in (
            self.observatory_clients
        ):

            try:

                await client.send_json(
                    message
                )

            except Exception:

                disconnected.append(
                    client
                )

        for client in disconnected:

            self.observatory_clients.discard(
                client
            )
