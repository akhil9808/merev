"""
IMP-005 canonical DecisionEngine contract regression tests.

Validates:
- all nine canonical outcomes
- deterministic outcome precedence
- canonical target routing
- legacy intent compatibility
- DecisionPayload validation
"""

from core.decision_engine import (
    CANONICAL_OUTCOMES,
    DecisionEngine,
    DecisionPayload,
)


def test_all_canonical_outcomes():
    engine = DecisionEngine()

    cases = [
        (
            "hello",
            {},
            "Proceed",
            "task_engine",
        ),
        (
            "do something",
            {
                "requires_clarification": True,
            },
            "Clarify",
            "conversation",
        ),
        (
            "delete this",
            {
                "requires_confirmation": True,
            },
            "Confirm",
            "conversation",
        ),
        (
            "restricted request",
            {
                "refuse": True,
            },
            "Refuse",
            "conversation",
        ),
        (
            "handle these tasks",
            {
                "split": True,
            },
            "Split",
            "task_engine",
        ),
        (
            "make this a long term goal",
            {
                "elevate": True,
            },
            "Elevate",
            "goal_manager",
        ),
        (
            "remind me tomorrow",
            {},
            "Remind",
            "scheduler",
        ),
        (
            "run in background",
            {},
            "Background",
            "scheduler",
        ),
        (
            "keep monitoring this",
            {},
            "Autonomous Workflow",
            "events",
        ),
    ]

    observed = set()

    for (
        user_input,
        context,
        expected_outcome,
        expected_target,
    ) in cases:

        payload = engine.evaluate_request(
            user_input,
            context=context,
        )

        assert (
            payload.outcome
            == expected_outcome
        )

        assert (
            payload.target
            == expected_target
        )

        assert (
            payload.target
            == engine.get_outcome_routing(
                payload.outcome
            )
        )

        observed.add(
            payload.outcome
        )

    assert observed == set(
        CANONICAL_OUTCOMES
    )


def test_outcome_precedence():
    engine = DecisionEngine()

    cases = [
        (
            {
                "refuse": True,
                "requires_confirmation": True,
            },
            "Refuse",
        ),
        (
            {
                "requires_confirmation": True,
                "requires_clarification": True,
            },
            "Confirm",
        ),
        (
            {
                "requires_clarification": True,
                "elevate": True,
            },
            "Clarify",
        ),
        (
            {
                "elevate": True,
                "split": True,
            },
            "Elevate",
        ),
        (
            {
                "split": True,
            },
            "Split",
        ),
    ]

    for context, expected in cases:

        payload = engine.evaluate_request(
            "remind me tomorrow",
            context=context,
        )

        assert (
            payload.outcome
            == expected
        )


def test_legacy_intent_compatibility():
    engine = DecisionEngine()

    cases = {
        (
            "learn from "
            "https://github.com/example/repo"
        ): "learning",
        "check https://example.com": "chat",
        "open downloads": "chat",
        "open github": "chat",
        "search latest AI news": "chat",
        "create tool for weather": "tool",
        "use tool calculator": "tool",
        (
            r"check D:\Projects\Nexora\main.py"
        ): "chat",
        "run tests": "test",
        "what you learned": "memory",
        "implement this feature": "think",
        "hello": "chat",
    }

    for user_input, expected in cases.items():

        payload = engine.evaluate_request(
            user_input,
            context={
                "source": "main",
            },
        )

        assert (
            payload.intent
            == expected
        )


def test_invalid_payload_outcome_rejected():
    try:
        DecisionPayload(
            outcome="Invalid Outcome",
            target="nowhere",
            intent="chat",
            confidence=1.0,
            user_goal="test",
        )

    except ValueError:
        return

    raise AssertionError(
        "DecisionPayload accepted "
        "an invalid outcome."
    )


def run_tests():
    tests = [
        test_all_canonical_outcomes,
        test_outcome_precedence,
        test_legacy_intent_compatibility,
        test_invalid_payload_outcome_rejected,
    ]

    failures = []

    for test in tests:

        try:
            test()

            print(
                "PASS:",
                test.__name__,
            )

        except Exception as exc:

            failures.append(
                (
                    test.__name__,
                    exc,
                )
            )

            print(
                "FAIL:",
                test.__name__,
                "->",
                repr(exc),
            )

    print()
    print(
        "Tests:",
        len(tests),
    )

    print(
        "Failures:",
        len(failures),
    )

    assert not failures, failures

    print(
        "PASS: IMP-005 canonical "
        "decision contract is stable."
    )


if __name__ == "__main__":
    run_tests()
