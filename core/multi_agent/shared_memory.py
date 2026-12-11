class SharedMemory:

    def __init__(self):

        self.memory = []

        print(
            "[SharedMemory] Ready"
        )

    def add(
        self,
        item: str,
    ):

        self.memory.append(item)

    def get_all(self):

        return self.memory
