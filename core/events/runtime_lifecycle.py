"""
Canonical EventBus runtime lifecycle management.

IMP-013 Step 2J defines graceful shutdown ownership for the canonical
EventBus without coupling the transport-agnostic EventBus itself to
process signals, application entry points, or legacy runtime systems.

The lifecycle receives EventBus through dependency injection and drains
pending subscriber work before runtime termination.
"""

from __future__ import annotations

import threading
from typing import Any


class EventBusRuntimeLifecycle:
    """
    Own graceful shutdown coordination for the canonical EventBus.

    The lifecycle is intentionally small and transport agnostic:

    - EventBus is dependency injected;
    - shutdown is explicit;
    - shutdown is idempotent;
    - concurrent shutdown requests are serialized;
    - EventBus.drain(timeout) owns queue-draining semantics;
    - lifecycle code does not own process signals or application exit.
    """

    def __init__(
        self,
        event_bus: Any,
        drain_timeout: float | None = None,
    ) -> None:
        if event_bus is None:
            raise ValueError(
                "event_bus is required"
            )

        drain = getattr(
            event_bus,
            "drain",
            None,
        )

        if not callable(drain):
            raise TypeError(
                "event_bus must expose callable drain(timeout)"
            )

        if (
            drain_timeout is not None
            and (
                isinstance(drain_timeout, bool)
                or not isinstance(
                    drain_timeout,
                    (int, float),
                )
                or drain_timeout < 0
            )
        ):
            raise ValueError(
                "drain_timeout must be a non-negative "
                "number or None"
            )

        self._event_bus = event_bus
        self._drain_timeout = drain_timeout

        self._shutdown_lock = threading.Lock()
        self._shutdown_complete = False
        self._drain_result: bool | None = None

    @property
    def is_shutdown(self) -> bool:
        """Return whether graceful shutdown has completed."""

        with self._shutdown_lock:
            return self._shutdown_complete

    @property
    def drain_result(self) -> bool | None:
        """
        Return the result produced by the first drain operation.

        None means shutdown has not completed yet.
        """

        with self._shutdown_lock:
            return self._drain_result

    def shutdown(
        self,
        timeout: float | None = None,
    ) -> bool:
        """
        Stop canonical EventBus publication and drain subscriber work.

        The first caller invokes EventBus.drain(). Subsequent callers
        return the original result without draining a second time.
        """

        effective_timeout = (
            self._drain_timeout
            if timeout is None
            else timeout
        )

        if (
            effective_timeout is not None
            and (
                isinstance(effective_timeout, bool)
                or not isinstance(
                    effective_timeout,
                    (int, float),
                )
                or effective_timeout < 0
            )
        ):
            raise ValueError(
                "timeout must be a non-negative "
                "number or None"
            )

        with self._shutdown_lock:
            if self._shutdown_complete:
                return bool(
                    self._drain_result
                )

            result = self._event_bus.drain(
                timeout=effective_timeout
            )

            self._drain_result = bool(result)
            self._shutdown_complete = True

            return self._drain_result