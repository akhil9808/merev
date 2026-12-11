import time


class ContinuousLoop:

    def __init__(self):

        self.cycles = 0

        self.running = False

        print(
            "[ContinuousLoop] Ready"
        )

    # ---------------------------------------------------------
    # START
    # ---------------------------------------------------------

    def start(self):

        self.running = True

    # ---------------------------------------------------------
    # STOP
    # ---------------------------------------------------------

    def stop(self):

        self.running = False

    # ---------------------------------------------------------
    # STEP
    # ---------------------------------------------------------

    def step(self) -> dict:

        self.cycles += 1

        return {
            "cycle": self.cycles,
            "timestamp": time.time(),
            "status": "running",
        }