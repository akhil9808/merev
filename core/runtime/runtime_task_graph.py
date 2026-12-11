class RuntimeTaskGraph:

    def __init__(self):

        self._graph = {}

        print(
            "[RuntimeTaskGraph] Ready"
        )

    # ---------------------------------------------------------
    # ADD TASK
    # ---------------------------------------------------------

    def add_task(
        self,
        runtime_id,
    ):

        if runtime_id not in (
            self._graph
        ):

            self._graph[
                runtime_id
            ] = []

    # ---------------------------------------------------------
    # ADD DEPENDENCY
    # ---------------------------------------------------------

    def add_dependency(
        self,
        runtime_id,
        depends_on,
    ):

        self.add_task(runtime_id)

        self.add_task(depends_on)

        if depends_on not in (
            self._graph[runtime_id]
        ):

            self._graph[
                runtime_id
            ].append(depends_on)

    # ---------------------------------------------------------
    # GET DEPENDENCIES
    # ---------------------------------------------------------

    def get_dependencies(
        self,
        runtime_id,
    ):

        return self._graph.get(
            runtime_id,
            []
        )

    # ---------------------------------------------------------
    # GET GRAPH
    # ---------------------------------------------------------

    def graph(self):

        return dict(self._graph)

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        return {
            "tasks": len(
                self._graph
            )
        }