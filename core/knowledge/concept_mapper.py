import re
from core.knowledge.concept_ontology import (
    ConceptOntology
)


class ConceptMapper:

    def __init__(self):

        self.alias_map = {
            "open ai": "OpenAI",
            "openai": "OpenAI",
            "openai.com": "OpenAI",

            "youtube": "YouTube",
            "youtube.com": "YouTube",

            "github": "GitHub",
            "github.com": "GitHub",

            "ai": "Artificial Intelligence",
            "a.i.": "Artificial Intelligence",

            "llm": "Large Language Model",
            "llms": "Large Language Model",
        }
        self.ontology = (
            ConceptOntology()
        )
        print(
            "[ConceptMapper] Ready"
        )

    # ---------------------------------------------------------
    # NORMALIZE
    # ---------------------------------------------------------

    def normalize(
        self,
        concept: str,
    ) -> str:

        if not concept:
            return ""

        normalized = (
            self.ontology.normalize(
                concept
            )
        )

        return normalized

    # ---------------------------------------------------------
    # NORMALIZE LIST
    # ---------------------------------------------------------

    def normalize_list(
        self,
        concepts: list,
    ) -> list:

        normalized = []

        seen = set()

        for concept in concepts:

            value = self.normalize(
                concept
            )

            if not value:
                continue

            key = value.lower()

            if key in seen:
                continue

            seen.add(key)

            normalized.append(value)

        return normalized
    
    # ---------------------------------------------------------
    # RELATED CONCEPTS
    # ---------------------------------------------------------

    def expand_concepts(
        self,
        concepts: list,
    ) -> list:

        expanded = set()

        for concept in concepts:

            normalized = self.normalize(
                concept
            )

            expanded.add(
                normalized
            )

            related = (
                self.ontology.get_related(
                    normalized
                )
            )

            for item in related:
                expanded.add(item)

        return list(expanded)

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "aliases": len(
                self.alias_map
            ),
        }