class StatePersister:

    def __init__(self):

        self.state = {}

        print(
            "[StatePersister] Ready"
        )

    # ---------------------------------------------------------
    # SAVE
    # ---------------------------------------------------------

    def save(
        self,
        key: str,
        value,
    ):

        self.state[key] = value

    # ---------------------------------------------------------
    # LOAD
    # ---------------------------------------------------------

    def load(
        self,
        key: str,
    ):

        return self.state.get(
            key
        )