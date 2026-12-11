import json
import os
import time
import uuid


_GRAPH_PATH = os.path.join(
    "data",
    "knowledge_graph.json"
)


class KnowledgeGraph:

    def __init__(self):

        os.makedirs(
            os.path.dirname(_GRAPH_PATH),
            exist_ok=True,
        )

        self.nodes = {}
        self.edges = []

        self._load()

        print(
            "[KnowledgeGraph] Ready"
        )

    # ---------------------------------------------------------
    # LOAD
    # ---------------------------------------------------------

    def _load(self):

        if not os.path.exists(_GRAPH_PATH):
            return

        try:

            with open(
                _GRAPH_PATH,
                "r",
                encoding="utf-8",
            ) as f:

                data = json.load(f)

            self.nodes = data.get(
                "nodes",
                {}
            )

            self.edges = data.get(
                "edges",
                []
            )

        except Exception as e:

            print(
                "[KnowledgeGraph] "
                f"Load failed: {e}"
            )

    # ---------------------------------------------------------
    # SAVE
    # ---------------------------------------------------------

    def _save(self):

        try:

            with open(
                _GRAPH_PATH,
                "w",
                encoding="utf-8",
            ) as f:

                json.dump(
                    {
                        "nodes": self.nodes,
                        "edges": self.edges,
                    },
                    f,
                    indent=2,
                )

        except Exception as e:

            print(
                "[KnowledgeGraph] "
                f"Save failed: {e}"
            )

    # ---------------------------------------------------------
    # CREATE NODE
    # ---------------------------------------------------------

    def add_node(
        self,
        node_type: str,
        name: str,
        metadata: dict | None = None,
    ) -> str:

        metadata = metadata or {}

        node_id = str(
            uuid.uuid4()
        )

        self.nodes[node_id] = {
            "id": node_id,
            "type": node_type,
            "name": name,
            "metadata": metadata,
            "created_at": time.time(),
        }

        self._save()

        return node_id

    # ---------------------------------------------------------
    # EDGE
    # ---------------------------------------------------------

    def add_edge(
        self,
        source_id: str,
        target_id: str,
        relationship: str,
        weight: float = 1.0,
    ):

        self.edges.append(
            {
                "source": source_id,
                "target": target_id,
                "relationship": relationship,
                "weight": weight,
                "created_at": time.time(),
            }
        )

        self._save()

    # ---------------------------------------------------------
    # FIND NODE
    # ---------------------------------------------------------

    def find_nodes(
        self,
        name: str,
    ) -> list:

        results = []

        name = name.lower()

        for node in self.nodes.values():

            if name in node["name"].lower():
                results.append(node)

        return results

    # ---------------------------------------------------------
    # RELATIONSHIPS
    # ---------------------------------------------------------

    def get_relationships(
        self,
        node_id: str,
    ) -> list:

        results = []

        for edge in self.edges:

            if (
                edge["source"] == node_id
                or edge["target"] == node_id
            ):
                results.append(edge)

        return results

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "nodes": len(self.nodes),
            "edges": len(self.edges),
        }