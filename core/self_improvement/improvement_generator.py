class ImprovementGenerator:

    def __init__(self):

        print(
            "[ImprovementGenerator] Ready"
        )

    # ---------------------------------------------------------
    # GENERATE
    # ---------------------------------------------------------


    def generate(
        self,
        weaknesses: list,
    ) -> list:

        improvements = []

        for weakness in weaknesses:

            if not isinstance(weakness, str):
                continue

            lowered = weakness.lower()

            # ----------------------------------------------------
            # GOVERNED TOOL CREATION PROPOSAL
            #
            # Only emit a structured capability proposal when the
            # weakness explicitly describes a missing/needed tool.
            # ----------------------------------------------------

            tool_request = (
                "create tool" in lowered
                or "create a tool" in lowered
                or "need a tool" in lowered
                or "missing tool" in lowered
                or "tool capability" in lowered
            )

            if tool_request:

                description = weakness.strip()

                tool_name = (
                    "".join(
                        ch if ch.isalnum() else "_"
                        for ch in description.lower()
                    )
                    .strip("_")
                )

                tool_name = (
                    "_".join(
                        part
                        for part in tool_name.split("_")
                        if part
                    )
                )[:48].strip("_")

                if not tool_name:
                    tool_name = "generated_capability_tool"

                improvements.append(
                    {
                        "kind": "tool_creation",
                        "improvement": description,
                        "tool_name": tool_name,
                        "description": description,
                    }
                )

            if "memory" in lowered:

                improvements.append(
                    "Expand episodic and semantic memory ingestion"
                )

            if "reflection" in lowered:

                improvements.append(
                    "Increase reflection analysis depth"
                )

            if "planning" in lowered:

                improvements.append(
                    "Enhance planning decomposition complexity"
                )

            if "ontology" in lowered:

                improvements.append(
                    "Expand ontology and concept relationships"
                )

        unique = []

        for improvement in improvements:

            if improvement not in unique:
                unique.append(improvement)

        return unique

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "status":
                "ready"
        }