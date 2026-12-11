import json
import os
from collections import defaultdict


_GRAPH_PATH = os.path.join(
    "data",
    "observability",
    "execution_graph.json"
)


class TopologyGraph:

    def __init__(self):

        self.graph = self._load()

    # ---------------------------------------------------------
    # LOAD
    # ---------------------------------------------------------

    def _load(self):

        if not os.path.exists(
            _GRAPH_PATH
        ):

            return {
                "nodes": [],
                "edges": [],
            }

        try:

            with open(
                _GRAPH_PATH,
                "r",
                encoding="utf-8"
            ) as f:

                return json.load(f)

        except Exception:

            return {
                "nodes": [],
                "edges": [],
            }

    # ---------------------------------------------------------
    # RELOAD
    # ---------------------------------------------------------

    def reload(self):

        self.graph = self._load()

    # ---------------------------------------------------------
    # NODES
    # ---------------------------------------------------------

    def nodes(self):

        return self.graph.get(
            "nodes",
            []
        )

    # ---------------------------------------------------------
    # EDGES
    # ---------------------------------------------------------

    def edges(self):

        return self.graph.get(
            "edges",
            []
        )

    # ---------------------------------------------------------
    # GET NODE
    # ---------------------------------------------------------

    def get_node(
        self,
        node_id: str,
    ):

        for node in self.nodes():

            if node.get(
                "node_id"
            ) == node_id:

                return node

        return None

    # ---------------------------------------------------------
    # OUTGOING
    # ---------------------------------------------------------

    def outgoing_edges(
        self,
        node_id: str,
    ):

        return [
            edge
            for edge in self.edges()
            if edge.get(
                "source_id"
            ) == node_id
        ]

    # ---------------------------------------------------------
    # INCOMING
    # ---------------------------------------------------------

    def incoming_edges(
        self,
        node_id: str,
    ):

        return [
            edge
            for edge in self.edges()
            if edge.get(
                "target_id"
            ) == node_id
        ]

    # ---------------------------------------------------------
    # CONNECTED NODES
    # ---------------------------------------------------------

    def connected_nodes(
        self,
        node_id: str,
    ):

        connected = []

        for edge in self.edges():

            if edge.get(
                "source_id"
            ) == node_id:

                connected.append(
                    edge.get(
                        "target_id"
                    )
                )

        return connected

    # ---------------------------------------------------------
    # BUILD ADJACENCY
    # ---------------------------------------------------------

    def adjacency_map(self):

        adjacency = defaultdict(list)

        for edge in self.edges():

            source = edge.get(
                "source_id"
            )

            target = edge.get(
                "target_id"
            )

            adjacency[source].append(
                target
            )

        return dict(adjacency)

    # ---------------------------------------------------------
    # TRACE PATH
    # ---------------------------------------------------------

    def trace_path(
        self,
        start_node: str,
        max_depth: int = 10,
    ):

        adjacency = self.adjacency_map()

        visited = []

        def _walk(
            node,
            depth,
        ):

            if depth > max_depth:
                return

            visited.append(node)

            for child in adjacency.get(
                node,
                []
            ):

                if child not in visited:

                    _walk(
                        child,
                        depth + 1,
                    )

        _walk(
            start_node,
            0,
        )

        return visited

    # ---------------------------------------------------------
    # DETECT CYCLES
    # ---------------------------------------------------------

    def detect_cycles(self):

        adjacency = self.adjacency_map()

        visited = set()

        stack = set()

        cycles = []

        def _dfs(node):

            if node in stack:

                cycles.append(node)

                return

            if node in visited:
                return

            visited.add(node)

            stack.add(node)

            for child in adjacency.get(
                node,
                []
            ):

                _dfs(child)

            stack.remove(node)

        for node in adjacency:

            _dfs(node)

        return list(set(cycles))

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        return {
            "nodes": len(
                self.nodes()
            ),
            "edges": len(
                self.edges()
            ),
            "cycles": len(
                self.detect_cycles()
            ),
        }