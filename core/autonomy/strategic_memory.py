class StrategicMemory:

    def __init__(self):

        self.long_term_focus = []

        print(
            "[StrategicMemory] Ready"
        )

    # ---------------------------------------------------------
    # STORE
    # ---------------------------------------------------------

    def store_focus(
        self,
        topic: str,
    ):

        if topic not in self.long_term_focus:

            self.long_term_focus.append(
                topic
            )

    # ---------------------------------------------------------
    # GET
    # ---------------------------------------------------------

    def get_focus(self):

        return self.long_term_focus