class ScenarioGenerator:

    def __init__(self):

        print(
            "[ScenarioGenerator] Ready"
        )

    # ---------------------------------------------------------
    # GENERATE
    # ---------------------------------------------------------

    def generate(
        self,
        goal: str,
    ) -> list:

        return [
            f"Scenario: successful execution of {goal}",
            f"Scenario: partial completion of {goal}",
            f"Scenario: failure during {goal}",
        ]