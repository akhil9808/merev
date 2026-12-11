class CognitionBus:

    def __init__(self):

        self.listeners = {}

        self.history = []

        print(
            "[CognitionBus] Ready"
        )

    # ---------------------------------------------------------
    # SUBSCRIBE
    # ---------------------------------------------------------

    def subscribe(
        self,
        event_name: str,
        callback,
    ):

        if (
            event_name
            not in self.listeners
        ):

            self.listeners[
                event_name
            ] = []

        self.listeners[
            event_name
        ].append(
            callback
        )

    # ---------------------------------------------------------
    # PUBLISH
    # ---------------------------------------------------------

    def publish(
        self,
        event_name: str,
        payload: dict,
    ):

        event = {

            "event":
                event_name,

            "payload":
                payload,
        }

        self.history.append(
            event
        )

        callbacks = (
            self.listeners.get(
                event_name,
                []
            )
        )

        for callback in callbacks:

            try:

                callback(
                    payload
                )

            except Exception as e:

                print(
                    "[CognitionBus] Listener error:",
                    e,
                )

    # ---------------------------------------------------------
    # HISTORY
    # ---------------------------------------------------------

    def get_history(
        self,
    ) -> list:

        return self.history