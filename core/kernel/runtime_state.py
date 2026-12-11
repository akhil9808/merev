import time


class RuntimeState:

    def __init__(self):

        self.started_at = (
            time.time()
        )

        self.cycles = 0

        self.last_query = ""

        self.last_result = {}

        self.status = (
            "running"
        )

        print(
            "[RuntimeState] Ready"
        )

    # ---------------------------------------------------------
    # UPDATE
    # ---------------------------------------------------------

    def update(
        self,
        query: str,
        result: dict,
    ):

        self.cycles += 1

        self.last_query = (
            query
        )

        self.last_result = (
            result
        )

    # ---------------------------------------------------------
    # SNAPSHOT
    # ---------------------------------------------------------

    def snapshot(
        self,
    ) -> dict:

        uptime = int(
            time.time()
            - self.started_at
        )

        return {
            "status":
                self.status,

            "cycles":
                self.cycles,

            "uptime_seconds":
                uptime,

            "last_query":
                self.last_query,
        }