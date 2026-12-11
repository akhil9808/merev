from core.execution.improvement_contract import ImprovementSpec

class ActionRouter:

    def __init__(self):

        print(
            "[ActionRouter] Ready"
        )

    # ---------------------------------------------------------
    # ROUTE
    # ---------------------------------------------------------

    def route(
        self,
        improvements: list,
    ) -> list:

        routed = []

        for improvement in improvements:

            if (
                isinstance(improvement, dict)
                and improvement.get("execution_mode") == "governed_tool"
            ):
                try:
                    spec = ImprovementSpec.from_dict(improvement)
                except Exception:
                    proposal_text = str(
                        improvement.get(
                            "improvement",
                            "",
                        )
                    ).strip()

                    spec = ImprovementSpec.unsupported(
                        improvement=(
                            proposal_text
                            or "Invalid governed tool improvement"
                        ),
                        target_system="tool_system",
                    )

                routed.append({
                    "improvement": spec.improvement,
                    "target_system": spec.target_system,
                    "spec": spec.to_dict(),
                })

                continue

            if (
                isinstance(improvement, dict)
                and improvement.get("kind") == "tool_creation"
            ):

                tool_name = str(
                    improvement.get(
                        "tool_name",
                        ""
                    )
                ).strip()

                description = str(
                    improvement.get(
                        "description",
                        ""
                    )
                ).strip()

                proposal_text = str(
                    improvement.get(
                        "improvement",
                        description,
                    )
                ).strip()

                if not tool_name or not description:
                    spec = ImprovementSpec.unsupported(
                        improvement=proposal_text,
                        target_system="tool_system",
                    )
                else:
                    spec = ImprovementSpec.governed_tool_creation(
                        improvement=proposal_text,
                        tool_name=tool_name,
                        description=description,
                    )

                routed.append({
                    "improvement": proposal_text,
                    "target_system": spec.target_system,
                    "spec": spec.to_dict(),
                })

                continue

            target_system = self._detect_target(
                improvement
            )

            spec = ImprovementSpec.unsupported(
                improvement=improvement,
                target_system=target_system,
            )

            routed.append({
                "improvement": improvement,
                "target_system": target_system,
                "spec": spec.to_dict(),
            })

        return routed

    # ---------------------------------------------------------
    # TARGET DETECTION
    # ---------------------------------------------------------

    def _detect_target(
        self,
        text: str,
    ) -> str:

        lowered = text.lower()

        if "memory" in lowered:
            return "memory_system"

        if "reflection" in lowered:
            return "reflection_system"

        if "planning" in lowered:
            return "planning_system"

        if "ontology" in lowered:
            return "ontology_system"

        return "general_system"

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "status":
                "ready"
        }