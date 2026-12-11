class EvolutionHistory:

    def __init__(self):

        self.events = []

        print(
            "[EvolutionHistory] Ready"
        )

    # ---------------------------------------------------------
    # RECORD
    # ---------------------------------------------------------

    def record(
        self,
        event: str,
    ):

        self.events.append(
            event
        )

    # ---------------------------------------------------------
    # GET
    # ---------------------------------------------------------

    def get_history(self):

        return self.events