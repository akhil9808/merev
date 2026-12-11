from __future__ import annotations


class AutonomousUpgradeDecision:

    def __init__(
        self,
        allowed: bool,
        reason: str,
    ) -> None:

        self.allowed = bool(
            allowed
        )

        self.reason = str(
            reason
        )


class AutonomousUpgradePolicy:
    """
    Independent policy deciding whether an already-approved
    improvement may enter the autonomous upgrade path.

    This policy does not generate code and does not mutate files.
    """

    MIN_SAMPLE_SIZE = 3
    MIN_CONFIDENCE_SCORE = 70.0

    @classmethod
    def evaluate(
        cls,
        proposal: dict,
    ) -> AutonomousUpgradeDecision:

        if not isinstance(
            proposal,
            dict,
        ):
            return AutonomousUpgradeDecision(
                False,
                "proposal must be a dict",
            )

        if proposal.get(
            "status"
        ) != "approved":
            return AutonomousUpgradeDecision(
                False,
                "proposal is not approved",
            )

        if proposal.get(
            "source"
        ) != "approved_experience_lesson":
            return AutonomousUpgradeDecision(
                False,
                "proposal is not sourced from approved experience learning",
            )

        spec = proposal.get(
            "spec"
        )

        if not isinstance(
            spec,
            dict,
        ):
            return AutonomousUpgradeDecision(
                False,
                "proposal spec is required",
            )

        if spec.get(
            "execution_mode"
        ) != "unsupported":
            return AutonomousUpgradeDecision(
                False,
                "proposal execution mode is not governed",
            )

        target = str(
            proposal.get(
                "target_file",
                "",
            )
        ).strip()

        if not target:
            return AutonomousUpgradeDecision(
                False,
                "proposal target_file is required",
            )

        evidence = proposal.get(
            "evidence"
        )

        if not isinstance(
            evidence,
            dict,
        ):
            return AutonomousUpgradeDecision(
                False,
                "proposal evidence is required",
            )

        try:

            sample_size = int(
                evidence.get(
                    "sample_size",
                    0,
                )
            )

            confidence_score = float(
                evidence.get(
                    "confidence_score",
                    0,
                )
            )

        except (
            TypeError,
            ValueError,
        ):

            return AutonomousUpgradeDecision(
                False,
                "proposal evidence is malformed",
            )

        if sample_size < (
            cls.MIN_SAMPLE_SIZE
        ):

            return AutonomousUpgradeDecision(
                False,
                "proposal evidence sample is insufficient",
            )

        if confidence_score < (
            cls.MIN_CONFIDENCE_SCORE
        ):

            return AutonomousUpgradeDecision(
                False,
                "proposal confidence is insufficient",
            )

        return AutonomousUpgradeDecision(
            True,
            "proposal is eligible for autonomous governed evaluation",
        )