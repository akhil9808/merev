class CuriosityEngine:

    def __init__(self):

        print(
            "[CuriosityEngine] Ready"
        )

    # ---------------------------------------------------------
    # GENERATE QUESTIONS
    # ---------------------------------------------------------

    def generate(
        self,
        gaps: list,
    ) -> list:

        questions = []

        for gap in gaps:

            questions.append(
                f"How can Nexora improve {gap}?"
            )

        return questions