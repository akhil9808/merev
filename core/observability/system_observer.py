import time
from typing import Optional

from core.observability.event_trace import (
    EventTrace
)

from core.observability.recursion_detector import (
    RecursionDetector
)

from core.observability.serialization import (
    safe_serialize
)


class SystemObserver:

    def __init__(self):

        self.event_trace = EventTrace()

        self.recursion_detector = (
            RecursionDetector(
                max_depth=15
            )
        )

    # ---------------------------------------------------------
    # ENTER EVENT
    # ---------------------------------------------------------

    def enter_event(
        self,
        event_name: str,
    ):

        self.recursion_detector.enter(
            event_name
        )

    # ---------------------------------------------------------
    # EXIT EVENT
    # ---------------------------------------------------------

    def exit_event(self):

        self.recursion_detector.exit()

    # ---------------------------------------------------------
    # CURRENT DEPTH
    # ---------------------------------------------------------

    def current_depth(self):

        return len(
            self.recursion_detector.stack()
        )

    # ---------------------------------------------------------
    # TRACE EVENT
    # ---------------------------------------------------------

    def trace_event(
        self,
        event_name: str,
        payload=None,
        source: str = "",
    ):

        self.event_trace.trace_event(
            event_name=event_name,
            payload=safe_serialize(
                payload
            ),
            source=source,
            depth=self.current_depth(),
        )

    # ---------------------------------------------------------
    # STACK
    # ---------------------------------------------------------

    def stack(self):

        return (
            self.recursion_detector
            .stack()
        )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        return {
            "depth": self.current_depth(),
            "stack": self.stack(),
            "timestamp": time.time(),
        }