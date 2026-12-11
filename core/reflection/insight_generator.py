class InsightGenerator:

    def __init__(self):

        print(
            "[InsightGenerator] Ready"
        )

    # ---------------------------------------------------------
    # GENERATE
    # ---------------------------------------------------------

    def generate(
        self,
        concept_clusters: dict,
        patterns: list,
    ) -> list:

        insights = []

        # -------------------------------------------------
        # TOP CONCEPTS
        # -------------------------------------------------

        sorted_clusters = sorted(
            concept_clusters.items(),
            key=lambda x:
                x[1]["importance"],
            reverse=True,
        )

        top_concepts = sorted_clusters[:5]

        if top_concepts:

            concept_names = [
                c[0]
                for c in top_concepts
            ]

            insights.append(
                "Dominant cognitive focus areas: "
                + ", ".join(concept_names)
            )

        # -------------------------------------------------
        # PATTERN-BASED INSIGHTS
        # -------------------------------------------------

        for pattern in patterns:

            lowered = pattern.lower()

            if "agent" in lowered:

                insights.append(
                    "Nexora is increasingly focused on autonomous agent systems"
                )

            if "retrieval" in lowered:

                insights.append(
                    "Retrieval and memory architectures are becoming a major research priority"
                )

            if "language-model" in lowered:

                insights.append(
                    "Large language model ecosystems are central to ongoing cognition research"
                )

            if "knowledge architecture" in lowered:

                insights.append(
                    "Knowledge graphs and ontology systems are recurring architectural themes"
                )

            if "cognitive architecture" in lowered:

                insights.append(
                    "Long-term persistent cognition development is accelerating"
                )

        # -------------------------------------------------
        # REMOVE DUPLICATES
        # -------------------------------------------------

        unique = []

        for insight in insights:

            if insight not in unique:
                unique.append(
                    insight
                )

        return unique

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "status": "ready"
        }   