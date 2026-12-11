class WorldModel:

    def __init__(self):

        self.state = {
            "environment": "dynamic",
            "system_status": "evolving",
        }

        print(
            "[WorldModel] Ready"
        )

    # ---------------------------------------------------------
    # GET STATE
    # ---------------------------------------------------------

    def get_state(self):

        return self.state