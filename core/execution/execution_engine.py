from core.execution.task_executor import (
    TaskExecutor
)

from core.execution.action_router import (
    ActionRouter
)

from core.execution.execution_monitor import (
    ExecutionMonitor
)

from core.episodic.episodic_engine import (
    EpisodicEngine
)


class ExecutionEngine:

    def __init__(self):

        self.improvement_executor = TaskExecutor()
        self.router = (
            ActionRouter()
        )

        self.monitor = (
            ExecutionMonitor()
        )

        self.episodic = (
            EpisodicEngine()
        )

        print(
            "[ExecutionEngine] Ready"
        )

    def set_tool_creation_handler(
        self,
        handler,
    ) -> None:
        """Bind the governed improvement execution capability."""
        self.improvement_executor.set_handler(
            handler
        )

    # ---------------------------------------------------------
    # EXECUTE IMPROVEMENTS
    # ---------------------------------------------------------

    def execute_improvements(
        self,
        improvements: list,
    ) -> dict:

        routed = (
            self.router.route(
                improvements
            )
        )

        results = []

        for item in routed:

            result = (
                self.improvement_executor.execute(
                    item.get(
                        "spec",
                        item["improvement"],
                    )
                )
            )

            result["target_system"] = item[
                "target_system"
            ]

            self.monitor.record(
                result
            )

            self.episodic.remember(
                title=(
                    "Executed Improvement"
                ),

                description=(
                    item[
                        "improvement"
                    ]
                ),

                concepts=[
                    item[
                        "target_system"
                    ]
                ],

                outcome=(
                    result.get(
                        "details",
                        ""
                    )
                ),

                importance="high",
            )

            results.append(
                result
            )

        return {
            "results":
                results,

            "summary":
                self.monitor.summary(),
        }

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "systems": [
                "task_executor",
                "action_router",
                "execution_monitor",
                "episodic_engine",
            ]
        }
