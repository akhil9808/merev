from core.self_improvement.private_acceptance_evaluator import (
    PrivateAcceptanceDecision,
    PrivateAcceptanceEvaluator,
)


class AllowProvider:

    def evaluate(
        self,
        request,
    ):
        return {
            "allowed":
                True,
            "reason":
                "trusted private provider accepted",
        }


class DenyProvider:

    def evaluate(
        self,
        request,
    ):
        return {
            "allowed":
                False,
            "reason":
                "trusted private provider rejected",
        }


class InvalidProvider:

    def evaluate(
        self,
        request,
    ):
        return {
            "allowed":
                "yes",
            "reason":
                "invalid",
        }


def test_allowed_provider_controls_decision():

    evaluator = (
        PrivateAcceptanceEvaluator(
            AllowProvider()
        )
    )

    result = evaluator.evaluate(
        object()
    )

    assert result["allowed"] is True


def test_denied_provider_controls_decision():

    evaluator = (
        PrivateAcceptanceEvaluator(
            DenyProvider()
        )
    )

    result = evaluator.evaluate(
        object()
    )

    assert result["allowed"] is False


def test_missing_provider_fails_closed():

    evaluator = (
        PrivateAcceptanceEvaluator()
    )

    result = evaluator.evaluate(
        object()
    )

    assert result["allowed"] is False

    assert (
        result["reason"]
        == (
            "trusted private acceptance "
            "provider unavailable"
        )
    )


def test_invalid_provider_decision_is_rejected():

    evaluator = (
        PrivateAcceptanceEvaluator(
            InvalidProvider()
        )
    )

    import pytest

    with pytest.raises(
        TypeError,
        match="allowed.*bool",
    ):
        evaluator.evaluate(
            object()
        )


def test_decision_dataclass_exists():

    decision = (
        PrivateAcceptanceDecision(
            allowed=False,
            reason="rejected",
        )
    )

    assert decision.allowed is False
    assert decision.reason == "rejected"
