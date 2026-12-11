class AutonomousLoop:

    def __init__(self):

        self.cycles = 0

        print(
            "[AutonomousLoop] Ready"
        )

    def step(self):

        self.cycles += 1

        return {
            "cycle": self.cycles,
            "status": "running",
        }
