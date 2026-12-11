import json
import time
from typing import Dict, List

from core.memory.memory_ranker import (
    MemoryRanker
)

from core.memory.memory_query_engine import (
    MemoryQueryEngine
)

from core.memory.relationship_engine import (
    RelationshipEngine
)

from core.knowledge.knowledge_graph import (
    KnowledgeGraph
)


class MemoryOrchestrator:

    def __init__(
        self,
        query_engine=None,
        memory_hub=None,
    ):

        self.memory_query_engine = (
            query_engine
            if query_engine is not None
            else MemoryQueryEngine()
        )

        self.memory_hub = memory_hub

        self.memory_ranker = (
            MemoryRanker()
        )

        try:

            self.relationship_engine = (
                RelationshipEngine(
                    db_conn=self.memory_query_engine.indexer._conn
                )
            )

        except Exception as e:

            print(
                "[MemoryOrchestrator] "
                f"RelationshipEngine unavailable: {e}"
            )

            self.relationship_engine = None

        self.knowledge_graph = (
            KnowledgeGraph()
        )


    # ---------------------------------------------------------
    # BUILD CONTEXT
    # ---------------------------------------------------------

    def build_context(
        self,
        user_input: str,
    ):

        related_memories = (
            self._retrieve_memories(
                user_input
            )
        )

        related_knowledge = (
            self._retrieve_knowledge(
                user_input
            )
        )

        related_relationships = (
            self._retrieve_relationships(
                user_input
            )
        )

        return {
            "user_input": user_input,
            "relevant_memories": (
                related_memories
            ),
            "knowledge": (
                related_knowledge
            ),
            "relationships": (
                related_relationships
            ),
            "generated_at": time.time(),
        }

    # ---------------------------------------------------------
    # STORE EXECUTION RESULT
    # ---------------------------------------------------------

    def store_execution_result(
        self,
        state,
    ):

        memory_entry = {
            "type": "episodic",
            "goal": state.goal,
            "intent": state.intent,
            "success": state.success,
            "reflection": (
                state.reflection_output
            ),
            "execution_results": (
                state.execution_results
            ),
            "created_at": time.time(),
        }

        state.memory_updates.append(
            memory_entry
        )

        return memory_entry

    # ---------------------------------------------------------
    # RETRIEVE MEMORIES
    # ---------------------------------------------------------

    def _retrieve_memories(
        self,
        query: str,
    ) -> List[Dict]:

        try:

            memories = (
                self.memory_query_engine
                .search_text(
                    query=query,
                    limit=5,
                )
            )

            return (
                self.memory_ranker
                .rank(
                    query,
                    memories,
                )
            )

        except Exception as e:

            print(
                "[MemoryOrchestrator] "
                f"Memory retrieval failed: {e}"
            )

        return []

    # ---------------------------------------------------------
    # RETRIEVE KNOWLEDGE
    # ---------------------------------------------------------

    def _retrieve_knowledge(
        self,
        query: str,
    ) -> List[Dict]:

        results = []

        # Persisted semantic knowledge is owned by MemoryHub.
        # MemoryHub.recall() is the canonical read boundary.
        if self.memory_hub is not None:
            try:
                payload = self.memory_hub.recall(query)

                if payload:
                    if isinstance(payload, list):
                        semantic_results = payload
                    else:
                        semantic_results = json.loads(payload)

                    if isinstance(semantic_results, dict):
                        semantic_results = [semantic_results]

                    if isinstance(semantic_results, list):
                        results.extend(
                            item
                            for item in semantic_results
                            if isinstance(item, dict)
                        )

            except Exception as e:
                print(
                    "[MemoryOrchestrator] "
                    f"Semantic knowledge retrieval failed: {e}"
                )

        # Preserve the existing knowledge graph retrieval path.
        try:

            graph_results = (
                self.knowledge_graph
                .find_nodes(
                    query
                )
            )

            if isinstance(graph_results, list):
                results.extend(
                    item
                    for item in graph_results
                    if isinstance(item, dict)
                )

        except Exception as e:

            print(
                "[MemoryOrchestrator] "
                f"Knowledge graph retrieval failed: {e}"
            )

        return results


    # ---------------------------------------------------------
    # RETRIEVE RELATIONSHIPS
    # ---------------------------------------------------------

    def _retrieve_relationships(
        self,
        query: str,
    ) -> List[Dict]:

        try:

            if hasattr(
                self.relationship_engine,
                "search_relationships"
            ):

                return (
                    self.relationship_engine
                    .search_relationships(
                        query
                    )
                )

        except Exception as e:

            print(
                "[MemoryOrchestrator] "
                f"Relationship retrieval failed: {e}"
            )

        return []

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        return {
            "memory_ranker": (
                self.memory_ranker
                is not None
            ),
            "relationship_engine": (
                self.relationship_engine
                is not None
            ),
            "knowledge_graph": (
                self.knowledge_graph
                is not None
            ),
        }