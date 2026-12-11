class ResearchDirector:

    def __init__(self):

        print(
            "[ResearchDirector] Ready"
        )

    # ---------------------------------------------------------
    # DIRECT
    # ---------------------------------------------------------

    def direct(
        self,
        issues: list,
    ) -> list:

        topics = []

        for issue in issues:

            lower = issue.lower()

            if "memory" in lower:

                topics.append(
                    "vector retrieval optimization"
                )

            if "semantic" in lower:

                topics.append(
                    "ontology expansion"
                )

            if "reasoning" in lower:

                topics.append(
                    "causal inference systems"
                )

        return list(
            set(topics)
        )