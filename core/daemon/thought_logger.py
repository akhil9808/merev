class ThoughtLogger:

    def __init__(self):

        self.logs = []

        print(
            "[ThoughtLogger] Ready"
        )

    # ---------------------------------------------------------
    # LOG
    # ---------------------------------------------------------

    def log(
        self,
        cognition_result: dict,
    ):

        self.logs.append(
            cognition_result
        )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        return {
            "logged_thoughts":
                len(self.logs)
        }