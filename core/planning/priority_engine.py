class PriorityEngine:

    def __init__(self):

        print(
            "[PriorityEngine] Ready"
        )

    # ---------------------------------------------------------
    # SCORE
    # ---------------------------------------------------------

    def score(
        self,
        task: str,
    ) -> int:

        lowered = (
            task.lower()
        )

        score = 0

        critical_keywords = [
            "memory",
            "reasoning",
            "cognition",
            "planning",
            "autonomous",
        ]

        medium_keywords = [
            "research",
            "roadmap",
            "execution",
        ]

        for keyword in critical_keywords:

            if keyword in lowered:
                score += 10

        for keyword in medium_keywords:

            if keyword in lowered:
                score += 5

        return score

    # ---------------------------------------------------------
    # PRIORITIZE
    # ---------------------------------------------------------

    def prioritize(
        self,
        tasks: list,
    ) -> list:

        ranked = []

        for task in tasks:

            ranked.append({
                "task": task,
                "priority_score":
                    self.score(task),
            })

        ranked = sorted(
            ranked,
            key=lambda x:
                x["priority_score"],
            reverse=True,
        )

        return ranked

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "status":
                "ready"
        }