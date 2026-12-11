import time


class RuntimeEventStream:

    def __init__(self):

        self._events = []

        print(
            "[RuntimeEventStream] Ready"
        )

    # ---------------------------------------------------------
    # EMIT EVENT
    # ---------------------------------------------------------

    def emit(
        self,
        event_type,
        payload,
    ):

        event = {
            "event_type": event_type,
            "payload": payload,
            "timestamp": time.time(),
        }

        self._events.append(
            event
        )

        return event

    # ---------------------------------------------------------
    # GET EVENTS
    # ---------------------------------------------------------

    def get_events(self):

        return list(
            self._events
        )

    # ---------------------------------------------------------
    # FILTER EVENTS
    # ---------------------------------------------------------

    def filter_events(
        self,
        event_type,
    ):

        return [
            event
            for event in self._events
            if event["event_type"]
            == event_type
        ]

    # ---------------------------------------------------------
    # CLEAR
    # ---------------------------------------------------------

    def clear(self):

        self._events = []

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        return {
            "events": len(
                self._events
            )
        }