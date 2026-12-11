from core.runtime.runtime_event_stream import (
    RuntimeEventStream
)


class RuntimeDecisionEngine:

    def __init__(self):

        self.event_stream = (
            RuntimeEventStream()
        )

        print(
            "[RuntimeDecisionEngine] Ready"
        )

    # ---------------------------------------------------------
    # OBSERVE EVENT
    # ---------------------------------------------------------

    def observe(
        self,
        event_type,
        payload,
    ):

        return self.event_stream.emit(
            event_type,
            payload,
        )

    # ---------------------------------------------------------
    # DECIDE
    # ---------------------------------------------------------

    def decide(
        self,
        runtime_state,
    ):

        status = runtime_state.get(
            "status",
            "unknown"
        )

        if status == "failed":

            return {
                "action": "recover"
            }

        if status == "completed":

            return {
                "action": "archive"
            }

        if status == "running":

            return {
                "action": "monitor"
            }

        return {
            "action": "idle"
        }

    # ---------------------------------------------------------
    # EVENTS
    # ---------------------------------------------------------

    def events(self):

        return self.event_stream.get_events()

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        return {
            "events": (
                self.event_stream
                .summary()
            )
        }