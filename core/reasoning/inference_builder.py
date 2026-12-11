class InferenceBuilder:

    def __init__(self):

        print(
            "[InferenceBuilder] Ready"
        )

    # ---------------------------------------------------------
    # BUILD
    # ---------------------------------------------------------

    def build(
        self,
        concepts: list,
    ) -> list:

        inferences = []

        lowered = [
            c.lower()
            for c in concepts
        ]

        if (
            "rag" in lowered
            and "ontology" in lowered
        ):

            inferences.append(
                "Ontology expansion may improve RAG retrieval quality"
            )

        if (
            "memory" in lowered
            and "planning" in lowered
        ):

            inferences.append(
                "Improved memory systems may enhance planning quality"
            )

        if (
            "ai agent" in lowered
            and "reflection" in lowered
        ):

            inferences.append(
                "Reflection systems may improve autonomous agents"
            )

        return inferences
