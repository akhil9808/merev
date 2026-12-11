from dataclasses import dataclass
from typing import Dict
from typing import List


# ---------------------------------------------------------
# RULE
# ---------------------------------------------------------

@dataclass
class DependencyRule:

    source_layer: str

    forbidden_layers: List[str]

    description: str


# ---------------------------------------------------------
# RULE SET
# ---------------------------------------------------------

class DependencyRules:

    def __init__(self):

        self.rules = self._build_rules()

    # ---------------------------------------------------------
    # BUILD RULES
    # ---------------------------------------------------------

    def _build_rules(self):

        return {

            # -------------------------------------------------
            # KERNEL
            # -------------------------------------------------

            "kernel": DependencyRule(

                source_layer="kernel",

                forbidden_layers=[
                    "autonomy",
                    "execution",
                    "planning",
                    "reasoning",
                    "multi_agent",
                ],

                description=(
                    "Kernel must remain "
                    "orchestration-only."
                ),
            ),

            # -------------------------------------------------
            # RUNTIME
            # -------------------------------------------------

            "runtime": DependencyRule(

                source_layer="runtime",

                forbidden_layers=[
                    "reasoning",
                    "reflection",
                    "planning",
                    "autonomy",
                    "metacognition",
                ],

                description=(
                    "Runtime layer must "
                    "not own cognition."
                ),
            ),

            # -------------------------------------------------
            # EXECUTION
            # -------------------------------------------------

            "execution": DependencyRule(

                source_layer="execution",

                forbidden_layers=[
                    "memory",
                    "knowledge",
                    "reflection",
                ],

                description=(
                    "Execution layer must "
                    "not directly own memory "
                    "or reflection systems."
                ),
            ),

            # -------------------------------------------------
            # OBSERVABILITY
            # -------------------------------------------------

            "observability": DependencyRule(

                source_layer="observability",

                forbidden_layers=[
                    "execution",
                    "autonomy",
                    "planning",
                    "reasoning",
                ],

                description=(
                    "Observability must "
                    "remain passive."
                ),
            ),

            # -------------------------------------------------
            # AUTONOMY
            # -------------------------------------------------

            "autonomy": DependencyRule(

                source_layer="autonomy",

                forbidden_layers=[
                    "kernel",
                ],

                description=(
                    "Autonomy layer must "
                    "not control kernel."
                ),
            ),
        }

    # ---------------------------------------------------------
    # GET RULE
    # ---------------------------------------------------------

    def get_rule(
        self,
        layer_name: str,
    ):

        return self.rules.get(
            layer_name
        )

    # ---------------------------------------------------------
    # ALL RULES
    # ---------------------------------------------------------

    def all_rules(self):

        return self.rules

    # ---------------------------------------------------------
    # CHECK VIOLATION
    # ---------------------------------------------------------

    def check_violation(
        self,
        source_layer: str,
        target_layer: str,
    ):

        rule = self.get_rule(
            source_layer
        )

        if not rule:

            return False

        return (
            target_layer
            in rule.forbidden_layers
        )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        result = {}

        for name, rule in (
            self.rules.items()
        ):

            result[name] = {
                "forbidden_layers":
                    rule.forbidden_layers,

                "description":
                    rule.description,
            }

        return result