from collections import Counter

from core.knowledge.entity_extractor import (
    EntityExtractor
)

from core.knowledge.concept_mapper import (
    ConceptMapper
)


class KnowledgeSynthesizer:

    def __init__(self):

        self.extractor = EntityExtractor()

        self.mapper = ConceptMapper()

        print(
            "[KnowledgeSynthesizer] Ready"
        )

    # ---------------------------------------------------------
    # SYNTHESIZE
    # ---------------------------------------------------------

    def synthesize(
        self,
        text: str,
    ) -> dict:

        entities = self.extractor.extract(
            text
        )

        concepts = self.mapper.normalize_list(
            entities.get(
                "concepts",
                []
            )
        )

        counter = Counter(
            concepts
        )

        dominant = counter.most_common(5)

        observations = []

        joined = " ".join(
            concepts
        ).lower()

        # -----------------------------------------------------
        # AI / TECH
        # -----------------------------------------------------

        if (
            "openai" in joined
            or "artificial intelligence" in joined
            or "large language model" in joined
        ):

            observations.append(
                "AI research cluster detected"
            )

        # -----------------------------------------------------
        # DEVELOPMENT
        # -----------------------------------------------------

        if (
            "github" in joined
        ):

            observations.append(
                "Software engineering research detected"
            )

        # -----------------------------------------------------
        # PERSONAL AI OS
        # -----------------------------------------------------

        if (
            "nexora" in joined
        ):

            observations.append(
                "Nexora architecture research detected"
            )

        return {
            "concepts": concepts,
            "dominant_concepts": dominant,
            "observations": observations,
        }

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "status": "ready",
        }