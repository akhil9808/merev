class TaskGraph:

    def __init__(self):

        self.nodes = []
        self.edges = []

        print(
            "[TaskGraph] Ready"
        )

    # ---------------------------------------------------------
    # BUILD
    # ---------------------------------------------------------

    def build(
        self,
        tasks: list,
    ) -> dict:

        self.nodes = []
        self.edges = []

        previous = None

        for item in tasks:

            task = item["task"]

            self.nodes.append(
                task
            )

            if previous:

                self.edges.append({
                    "from": previous,
                    "to": task,
                })

            previous = task

        return {
            "nodes":
                self.nodes,

            "edges":
                self.edges,
        }

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "nodes":
                len(self.nodes),

            "edges":
                len(self.edges),
        }