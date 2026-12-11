from core.knowledge.knowledge_graph import (
    KnowledgeGraph
)

from core.knowledge.entity_extractor import (
    EntityExtractor
)

from core.knowledge.concept_mapper import (
    ConceptMapper
)


class MemoryLinker:

    def __init__(self):

        self.graph = KnowledgeGraph()

        self.extractor = EntityExtractor()

        self.mapper = ConceptMapper()

        print(
            "[MemoryLinker] Ready"
        )

    # ---------------------------------------------------------
    # LINK TEXT
    # ---------------------------------------------------------

    def link_text(
        self,
        text: str,
        source_name: str = "",
    ) -> dict:

        entities = self.extractor.extract(
            text
        )

        raw_concepts = entities.get(
            "concepts",
            []
        )

        concepts = self.mapper.normalize_list(
            raw_concepts
        )

        created_nodes = []

        concept_ids = []

        for concept in concepts:

            existing = self.graph.find_nodes(
                concept
            )

            if existing:

                node_id = existing[0]["id"]

            else:

                node_id = self.graph.add_node(
                    node_type="concept",
                    name=concept,
                    metadata={
                        "source": source_name,
                    },
                )

            concept_ids.append(node_id)

            created_nodes.append(concept)

        # create relationships
        for i in range(len(concept_ids)):

            for j in range(i + 1, len(concept_ids)):

                self.graph.add_edge(
                    concept_ids[i],
                    concept_ids[j],
                    relationship="related",
                    weight=0.5,
                )

        return {
            "entities": entities,
            "normalized_concepts": concepts,
            "created_nodes": created_nodes,
            "summary": self.graph.summary(),
        }