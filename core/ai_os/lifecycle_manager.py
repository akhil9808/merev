class LifecycleManager:

    def __init__(self):

        self.state = "running"

        print(
            "[LifecycleManager] Ready"
        )

    def status(self):

        return self.state