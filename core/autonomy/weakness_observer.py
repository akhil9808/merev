class WeaknessObserver:

    def __init__(self):

        print(
            "[WeaknessObserver] Ready"
        )

    def observe(
        self,
        issues: list,
    ) -> dict:

        return {
            "weakness_count": len(issues),
            "weaknesses": issues,
        }