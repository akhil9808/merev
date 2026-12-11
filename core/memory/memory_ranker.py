from collections import Counter

from core.knowledge.entity_extractor import (
    EntityExtractor
)

from core.knowledge.concept_mapper import (
    ConceptMapper
)


class MemoryRanker:

    def __init__(self):

        self.extractor = (
            EntityExtractor()
        )

        self.mapper = (
            ConceptMapper()
        )

        self.category_boosts = {
            "code": 1.4,
            "research": 1.5,
            "ai": 1.6,
            "knowledge": 1.5,
            "travel": 1.1,
            "finance": 1.0,
            "identity": 0.8,
            "subtitle": 0.5,
        }

        print(
            "[MemoryRanker] Ready"
        )

    # ---------------------------------------------------------
    # RANK
    # ---------------------------------------------------------

    def rank(
        self,
        query: str,
        memories: list,
    ) -> list:

        query_entities = (
            self.extractor.extract(
                query
            )
        )

        query_concepts = (
            self.mapper.expand_concepts(
                self.mapper.normalize_list(
                    query_entities.get(
                        "concepts",
                        []
                    )
                )
            )
        )

        ranked = []

        for memory in memories:

            score = float(
                memory.get(
                    "score",
                    0.0,
                )
            )

            category = str(
                memory.get(
                    "category",
                    "",
                )
            ).lower()

            # -------------------------------------------------
            # CATEGORY BOOST
            # -------------------------------------------------

            score *= self.category_boosts.get(
                category,
                1.0,
            )

            summary = str(
                memory.get(
                    "summary",
                    "",
                )
            )

            keywords = memory.get(
                "keywords",
                []
            )

            tags = memory.get(
                "tags",
                []
            )

            combined = (
                summary
                + " "
                + " ".join(keywords)
                + " "
                + " ".join(tags)
            )

            extracted = (
                self.extractor.extract(
                    combined
                )
            )

            concepts = (
                self.mapper.expand_concepts(
                    self.mapper.normalize_list(
                        extracted.get(
                            "concepts",
                            []
                        )
                    )
                )
            )

            # -------------------------------------------------
            # CONCEPT MATCH BOOST
            # -------------------------------------------------

            overlap = set(
                query_concepts
            ).intersection(
                concepts
            )

            score += (
                len(overlap) * 5.0
            )

            # -------------------------------------------------
            # DIRECT QUERY BOOST
            # -------------------------------------------------

            lowered = combined.lower()

            for word in query.lower().split():

                if word in lowered:
                    score += 1.5

            ranked.append(
                {
                    **memory,
                    "rank_score": round(
                        score,
                        4,
                    ),
                    "matched_concepts": list(
                        overlap
                    ),
                }
            )

        ranked.sort(
            key=lambda x: x[
                "rank_score"
            ],
            reverse=True,
        )

        return ranked

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "category_boosts": len(
                self.category_boosts
            ),
        }