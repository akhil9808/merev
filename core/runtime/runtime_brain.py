from core.memory.memory_query_engine import (
    MemoryQueryEngine
)

from core.knowledge.knowledge_synthesizer import (
    KnowledgeSynthesizer
)
from core.memory.memory_ranker import (
    MemoryRanker
)
from core.knowledge.entity_extractor import (
    EntityExtractor
)

from core.knowledge.concept_mapper import (
    ConceptMapper
)

from core.memory.semantic_search import (
    _parse_query
)
class RuntimeBrain:

        def __init__(

            self,

            query_engine=None,
            ranker=None,
            synthesizer=None,
            extractor=None,
            mapper=None,
        ):

            self.query_engine = (
                query_engine
                if query_engine
                else MemoryQueryEngine()
            )

            self.ranker = (
                ranker
                if ranker
                else MemoryRanker()
            )

            self.synthesizer = (
                synthesizer
                if synthesizer
                else KnowledgeSynthesizer()
            )

            self.extractor = (
                extractor
                if extractor
                else EntityExtractor()
            )

            self.mapper = (
                mapper
                if mapper
                else ConceptMapper()
            )

            print(
                "[RuntimeBrain] Ready"
            )

        # ---------------------------------------------------------
        # THINK
        # ---------------------------------------------------------

        def think(
            self,
            query: str,
            limit: int = 5,
        ) -> dict:

            # -------------------------------------------------
            # QUERY UNDERSTANDING
            # -------------------------------------------------

            extracted_query = (
                self.extractor.extract(
                    query
                )
            )

            query_concepts = set(
                self.mapper.expand_concepts(
                    self.mapper.normalize_list(
                        extracted_query.get(
                            "concepts",
                            []
                        )
                    )
                )
            )

            # -------------------------------------------------
            # QUERY CATEGORY
            # -------------------------------------------------
            # Reuse the canonical SemanticSearch category
            # resolver instead of maintaining another mapping.
            parsed_query = _parse_query(query)
            query_category = parsed_query.category

            # -------------------------------------------------
            # MEMORY RETRIEVAL
            # -------------------------------------------------

            raw_memories = self.query_engine.search_text(
                query=query,
                limit=limit * 5,
            )

            ranked_memories = self.ranker.rank(
                query=query,
                memories=raw_memories,
            )

            # -------------------------------------------------
            # COGNITIVE FILTERING
            # -------------------------------------------------

            filtered = []

            for memory in ranked_memories:

                text = " ".join([
                    str(memory.get("summary", "")),
                    " ".join(memory.get("keywords", [])),
                    " ".join(memory.get("tags", [])),
                ])

                extracted = self.extractor.extract(
                    text
                )

                memory_concepts = set(
                    self.mapper.expand_concepts(
                        self.mapper.normalize_list(
                            extracted.get(
                                "concepts",
                                []
                            )
                        )
                    )
                )

                overlap = (
                    query_concepts
                    & memory_concepts
                )

                overlap_score = len(
                    overlap
                )

                semantic_score = float(
                    memory.get(
                        "rank_score",
                        0.0
                    )
                )

                # -------------------------------------------------
                # COGNITIVE CONFIDENCE
                # -------------------------------------------------

                confidence = (
                    semantic_score
                    + (overlap_score * 5)
                )

                memory[
                    "cognitive_confidence"
                ] = round(
                    confidence,
                    4
                )

                memory[
                    "matched_concepts"
                ] = sorted(
                    list(overlap)
                )

                # -------------------------------------------------
                # CATEGORY ALIGNMENT
                # -------------------------------------------------

                memory_category = str(
                    memory.get(
                        "category",
                        "",
                    )
                ).lower()

                category_match = (
                    bool(query_category)
                    and memory_category == query_category
                )

                # -------------------------------------------------
                # RELEVANCE FILTER
                # -------------------------------------------------

                if (
                    overlap_score > 0
                    or category_match
                    or semantic_score >= 8
                ):
                    filtered.append(
                        memory
                    )

            # -------------------------------------------------
            # FINAL SORT
            # -------------------------------------------------

            filtered.sort(
                key=lambda x:
                    x.get(
                        "cognitive_confidence",
                        0.0
                    ),
                reverse=True,
            )

            final_memories = filtered[:limit]

            # -------------------------------------------------
            # SYNTHESIS
            # -------------------------------------------------

            combined_text = ""

            for memory in final_memories:

                combined_text += (
                    str(memory.get("summary", ""))
                    + "\n"
                )

            synthesis = (
                self.synthesizer.synthesize(
                    combined_text
                )
            )

            return {
                "query": query,
                "query_concepts": sorted(
                    list(query_concepts)
                ),
                "memory_results": final_memories,
                "synthesis": synthesis,
            }

        # ---------------------------------------------------------
        # OBSERVE
        # ---------------------------------------------------------






        def capability_snapshot(self) -> dict:
            """Return the canonical read-only runtime capability snapshot."""
            profile = getattr(self, "capability_profile", None)

            if profile is None:
                return {
                    "schema": "MARK-021-A.1",
                    "status": "unavailable",
                    "reason": "RuntimeCapabilityProfile is not wired.",
                }

            return profile.snapshot()

        def capability_status(self, name: str) -> str:
            """Return the live status of one capability."""
            profile = getattr(self, "capability_profile", None)

            if profile is None:
                return "unavailable"

            return profile.capability_status(name)

        def capability_description(self, max_chars: int = 2400) -> str:
            """Return a compact runtime capability description."""
            profile = getattr(self, "capability_profile", None)

            if profile is None:
                return "Nexora runtime capability profile is not currently wired."

            return profile.describe(max_chars=max_chars)

        def observe(
            self,
            text: str,
        ) -> dict:

            return self.synthesizer.synthesize(
                text
            )

        # ---------------------------------------------------------
        # SUMMARY
        # ---------------------------------------------------------

        def summary(self) -> dict:

            return {
                "status": "ready",
                "modules": [
                    "memory_query_engine",
                    "knowledge_synthesizer",
                ],
            }
