import time


class SharedState:

    def __init__(self):

        self.state = {

            "started_at":
                time.time(),

            "cycles":
                0,

            "active_query":
                "",

            "last_result":
                {},

            "active_goal":
                "",

            "memory_context":
                [],

            "system_status":
                "running",

            "events":
                [],
        }

        print(
            "[SharedState] Ready"
        )

    # ---------------------------------------------------------
    # SET
    # ---------------------------------------------------------

    def set(
        self,
        key: str,
        value,
    ):

        self.state[key] = value

    # ---------------------------------------------------------
    # GET
    # ---------------------------------------------------------

    def get(
        self,
        key: str,
        default=None,
    ):

        return self.state.get(
            key,
            default,
        )

    # ---------------------------------------------------------
    # INCREMENT CYCLE
    # ---------------------------------------------------------

    def increment_cycle(
        self,
    ):

        self.state[
            "cycles"
        ] += 1

    # ---------------------------------------------------------
    # ADD EVENT
    # ---------------------------------------------------------

    def add_event(
        self,
        event: dict,
    ):

        self.state[
            "events"
        ].append(
            event
        )

    # ---------------------------------------------------------
    # SNAPSHOT
    # ---------------------------------------------------------

    def snapshot(
        self,
    ) -> dict:

        uptime = int(

            time.time()
            -
            self.state[
                "started_at"
            ]
        )

        return {

            "uptime_seconds":
                uptime,

            "cycles":
                self.state[
                    "cycles"
                ],

            "active_query":
                self.state[
                    "active_query"
                ],

            "active_goal":
                self.state[
                    "active_goal"
                ],

            "system_status":
                self.state[
                    "system_status"
                ],

            "event_count":
                len(
                    self.state[
                        "events"
                    ]
                ),
        }