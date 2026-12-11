import json
import os
import time
from threading import Lock


_GRAPH_PATH = os.path.join(
    "data",
    "observability",
    "execution_graph.json"
)


class ExecutionMap:

    _lock = Lock()

    def __init__(self):

        os.makedirs(
            os.path.dirname(
                _GRAPH_PATH
            ),
            exist_ok=True
        )

        if not os.path.exists(
            _GRAPH_PATH
        ):

            self._save({
                "nodes": [],
                "edges": [],
            })

    # ---------------------------------------------------------
    # LOAD
    # ---------------------------------------------------------

    def _load(self):

        try:

            with open(
                _GRAPH_PATH,
                "r",
                encoding="utf-8"
            ) as f:

                data = json.load(f)

            if not isinstance(
                data,
                dict
            ):

                return {
                    "nodes": [],
                    "edges": [],
                }

            data.setdefault(
                "nodes",
                []
            )

            data.setdefault(
                "edges",
                []
            )

            return data

        except Exception:

            return {
                "nodes": [],
                "edges": [],
            }

    # ---------------------------------------------------------
    # SAVE
    # ---------------------------------------------------------

    def _save(
        self,
        data,
    ):

        with self._lock:

            with open(
                _GRAPH_PATH,
                "w",
                encoding="utf-8"
            ) as f:

                json.dump(
                    data,
                    f,
                    indent=2
                )

    # ---------------------------------------------------------
    # ADD NODE
    # ---------------------------------------------------------

    def add_node(
        self,
        node_id: str,
        node_type: str,
        metadata=None,
    ):

        metadata = metadata or {}

        data = self._load()

        existing = [
            node
            for node in data["nodes"]
            if node.get("node_id")
            == node_id
        ]

        if existing:

            return False

        data["nodes"].append({
            "node_id": node_id,
            "node_type": node_type,
            "metadata": metadata,
            "created_at": time.time(),
        })

        self._save(data)

        return True

    # ---------------------------------------------------------
    # ADD EDGE
    # ---------------------------------------------------------

    def add_edge(
        self,
        source_id: str,
        target_id: str,
        edge_type: str,
        metadata=None,
    ):

        metadata = metadata or {}

        data = self._load()

        existing = [
            edge
            for edge in data["edges"]
            if (
                edge.get("source_id")
                == source_id
                and edge.get("target_id")
                == target_id
                and edge.get("edge_type")
                == edge_type
            )
        ]

        if existing:

            return False

        data["edges"].append({
            "source_id": source_id,
            "target_id": target_id,
            "edge_type": edge_type,
            "metadata": metadata,
            "created_at": time.time(),
        })

        self._save(data)

        return True

    # ---------------------------------------------------------
    # GET NODES
    # ---------------------------------------------------------

    def get_nodes(self):

        data = self._load()

        return data["nodes"]

    # ---------------------------------------------------------
    # GET EDGES
    # ---------------------------------------------------------

    def get_edges(self):

        data = self._load()

        return data["edges"]

    # ---------------------------------------------------------
    # GET NODE
    # ---------------------------------------------------------

    def get_node(
        self,
        node_id: str,
    ):

        data = self._load()

        for node in data["nodes"]:

            if (
                node.get("node_id")
                == node_id
            ):

                return node

        return None

    # ---------------------------------------------------------
    # CONNECTED EDGES
    # ---------------------------------------------------------

    def connected_edges(
        self,
        node_id: str,
    ):

        data = self._load()

        return [
            edge
            for edge in data["edges"]
            if (
                edge["source_id"]
                == node_id
                or edge["target_id"]
                == node_id
            )
        ]

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        data = self._load()

        return {
            "nodes": len(
                data["nodes"]
            ),
            "edges": len(
                data["edges"]
            ),
        }

    # ---------------------------------------------------------
    # CLEAR
    # ---------------------------------------------------------

    def clear(self):

        self._save({
            "nodes": [],
            "edges": [],
        })