class CognitionMetrics:

    def __init__(self):

        print(
            "[CognitionMetrics] Ready"
        )

    # ---------------------------------------------------------
    # SCORE
    # ---------------------------------------------------------

    def score(
        self,
        cognition_result: dict,
    ) -> dict:

        score = 0

        thought = cognition_result.get(
            "thought",
            {}
        )

        if thought.get(
            "query_concepts"
        ):

            score += 25

        if thought.get(
            "memory_results"
        ):

            score += 25

        if cognition_result.get(
            "research_topics"
        ):

            score += 25

        if cognition_result.get(
            "issues"
        ):

            score += 25

        return {
            "cognition_score":
                score,

            "maturity":
                "developing"
                if score < 75
                else "advanced",
        }