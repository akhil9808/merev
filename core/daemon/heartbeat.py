import time


class Heartbeat:

    def __init__(self):

        self.started_at = time.time()

        self.beats = 0

        print(
            "[Heartbeat] Ready"
        )

    # ---------------------------------------------------------
    # PULSE
    # ---------------------------------------------------------

    def pulse(self) -> dict:

        self.beats += 1

        return {
            "beats": self.beats,
            "uptime_seconds":
                round(
                    time.time() -
                    self.started_at,
                    2
                )
        }