from collections import defaultdict

from core.observability.dependency_rules import (
    DependencyRules
)

from core.observability.import_graph import (
    ImportGraph
)


class ArchitectureGuard:

    def __init__(self):

        self.import_graph = (
            ImportGraph()
        )

        self.rules = (
            DependencyRules()
        )

        self.graph = {}

    # ---------------------------------------------------------
    # BUILD GRAPH
    # ---------------------------------------------------------

    def build(self):

        self.graph = (
            self.import_graph.build()
        )

        return self.graph

    # ---------------------------------------------------------
    # DETERMINE LAYER
    # ---------------------------------------------------------

    def _layer_name(
        self,
        module_name: str,
    ):

        if "." not in module_name:

            return module_name

        return module_name.split(".")[0]

    # ---------------------------------------------------------
    # FIND VIOLATIONS
    # ---------------------------------------------------------

    def find_violations(self):

        violations = []

        for source, targets in (
            self.graph.items()
        ):

            source_layer = (
                self._layer_name(
                    source
                )
            )

            for target in targets:

                # ---------------------------------------------
                # ONLY INTERNAL IMPORTS
                # ---------------------------------------------

                if not target.startswith(
                    "core."
                ):
                    continue

                target_clean = (
                    target.replace(
                        "core.",
                        "",
                        1
                    )
                )

                target_layer = (
                    self._layer_name(
                        target_clean
                    )
                )

                violation = (
                    self.rules
                    .check_violation(
                        source_layer,
                        target_layer,
                    )
                )

                if violation:

                    violations.append({
                        "source_module":
                            source,

                        "source_layer":
                            source_layer,

                        "target_module":
                            target,

                        "target_layer":
                            target_layer,

                        "description":
                            (
                                self.rules
                                .get_rule(
                                    source_layer
                                )
                                .description
                            ),
                    })

        return violations

    # ---------------------------------------------------------
    # BUILD ADJACENCY
    # ---------------------------------------------------------

    def _adjacency(self):

        adjacency = defaultdict(list)

        for source, targets in (
            self.graph.items()
        ):

            for target in targets:

                if not target.startswith(
                    "core."
                ):
                    continue

                target_clean = (
                    target.replace(
                        "core.",
                        "",
                        1
                    )
                )

                adjacency[source].append(
                    target_clean
                )

        return adjacency

    # ---------------------------------------------------------
    # FIND CYCLES
    # ---------------------------------------------------------

    def find_cycles(self):

        adjacency = (
            self._adjacency()
        )

        visited = set()

        stack = set()

        cycles = []

        # -----------------------------------------------------
        # DFS
        # -----------------------------------------------------

        def dfs(node, path):

            visited.add(node)

            stack.add(node)

            path.append(node)

            for neighbor in (
                adjacency.get(node, [])
            ):

                if neighbor not in visited:

                    dfs(
                        neighbor,
                        path.copy()
                    )

                elif neighbor in stack:

                    cycle = (
                        path
                        + [neighbor]
                    )

                    cycles.append(cycle)

            stack.remove(node)

        # -----------------------------------------------------
        # RUN DFS
        # -----------------------------------------------------

        for node in adjacency:

            if node not in visited:

                dfs(node, [])

        return cycles

    # ---------------------------------------------------------
    # VALIDATE
    # ---------------------------------------------------------

    def validate(self):

        self.build()

        violations = (
            self.find_violations()
        )

        cycles = (
            self.find_cycles()
        )

        return {
            "summary": {
                "modules":
                    len(self.graph),

                "violations":
                    len(violations),

                "cycles":
                    len(cycles),
            },

            "violations":
                violations,

            "cycles":
                cycles,
        }

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        result = self.validate()

        return result["summary"]