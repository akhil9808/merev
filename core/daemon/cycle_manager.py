import time


class CycleManager:

    def __init__(
        self,
        interval_seconds: int = 5,
    ):

        self.interval_seconds = (
            interval_seconds
        )

        print(
            "[CycleManager] Ready"
        )

    # ---------------------------------------------------------
    # WAIT
    # ---------------------------------------------------------

    def wait_next_cycle(self):

        time.sleep(
            self.interval_seconds
        )