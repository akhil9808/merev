class RuntimeWatchdog:

    def __init__(self):

        print(
            "[RuntimeWatchdog] Ready"
        )

    # ---------------------------------------------------------
    # CHECK
    # ---------------------------------------------------------

    def check(
        self,
        cognition_result: dict,
    ) -> dict:

        issues = []

        thought = cognition_result.get(
            "thought",
            {}
        )

        if not thought.get(
            "memory_results"
        ):

            issues.append(
                "Memory retrieval instability"
            )

        if not thought.get(
            "query_concepts"
        ):

            issues.append(
                "Semantic cognition instability"
            )

        return {
            "status":
                "stable"
                if not issues
                else "degraded",

            "issues": issues,
        }