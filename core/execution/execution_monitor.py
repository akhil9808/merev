class ExecutionMonitor:

    def __init__(self):

        self.history = []

        print(
            "[ExecutionMonitor] Ready"
        )

    # ---------------------------------------------------------
    # RECORD
    # ---------------------------------------------------------

    def record(
        self,
        result: dict,
    ):

        self.history.append(
            result
        )

    # ---------------------------------------------------------
    # GET HISTORY
    # ---------------------------------------------------------

    def get_history(
        self,
    ) -> list:

        return self.history

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        completed = len([
            h for h in self.history
            if h.get("status")
            == "completed"
        ])

        return {
            "executions":
                len(self.history),

            "completed":
                completed,
        }