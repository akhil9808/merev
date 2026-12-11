class ChainOfThought:

    def __init__(self):

        print(
            "[ChainOfThought] Ready"
        )

    # ---------------------------------------------------------
    # BUILD CHAIN
    # ---------------------------------------------------------

    def build(
        self,
        query: str,
        hypotheses: list,
        inferences: list,
    ) -> list:

        chain = []

        chain.append(
            f"Query received: {query}"
        )

        for item in hypotheses:

            chain.append(
                f"Hypothesis: {item}"
            )

        for item in inferences:

            chain.append(
                f"Inference: {item}"
            )

        return chain
