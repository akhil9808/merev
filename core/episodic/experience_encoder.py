class ExperienceEncoder:

    def __init__(self):

        print(
            "[ExperienceEncoder] Ready"
        )

    # ---------------------------------------------------------
    # ENCODE
    # ---------------------------------------------------------

    def encode(
        self,
        title: str,
        description: str,
        concepts: list = None,
        outcome: str = "",
        importance: str = "normal",
        *,
        experience_id=None,
        parent_experience_id=None,
        root_experience_id=None,
        initiator=None,
        goal=None,
        evidence=None,
        context=None,
        decision=None,
        action=None,
        capability=None,
        tool_id=None,
        execution_location=None,
        actual_result=None,
        uncertainty=None,
        learned=None,
        quality=None,
        reflection=None,
        provenance=None,
        experience_status="created",
    ) -> dict:

        if concepts is None:
            concepts = []

        return {
            "title":
                title,

            "description":
                description,

            "concepts":
                concepts,

            "outcome":
                outcome,

            "importance":
                importance,

            "experience_id":
                experience_id,

            "parent_experience_id":
                parent_experience_id,

            "root_experience_id":
                root_experience_id,

            "initiator":
                initiator,

            "goal":
                goal,

            "evidence":
                evidence,

            "context":
                context,

            "decision":
                decision,

            "action":
                action,

            "capability":
                capability,

            "tool_id":
                tool_id,

            "execution_location":
                execution_location,

            "actual_result":
                actual_result,

            "uncertainty":
                uncertainty,

            "learned":
                learned,

            "quality":
                quality,

            "reflection":
                reflection,

            "provenance":
                provenance,

            "experience_status":
                experience_status,
        }

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "status":
                "ready"
        }
