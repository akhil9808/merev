class SelfMonitor:

    def __init__(self):

        print(
            "[SelfMonitor] Ready"
        )

    # ---------------------------------------------------------
    # ANALYZE
    # ---------------------------------------------------------

    def analyze(
        self,
        runtime_state: dict,
    ) -> list:

        issues = []

        if not runtime_state.get(
            "memory_results"
        ):

            issues.append(
                "Memory retrieval quality is low"
            )

        concepts = runtime_state.get(
            "query_concepts",
            []
        )

        if len(concepts) < 2:

            issues.append(
                "Semantic extraction depth is weak"
            )

        return issues