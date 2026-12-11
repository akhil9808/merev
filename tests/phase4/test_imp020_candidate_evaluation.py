import pytest

from core.self_improvement.self_modification_controller import (
    SelfModificationController,
)

from core.self_improvement.self_improvement_verification_registry import (
    SelfImprovementVerificationRegistry,
)

from core.self_improvement.trusted_verification_definitions import (
    TRUSTED_VERIFICATION_DEFINITIONS,
)


class FakeUpgradeEngine:

    def generate_code(self, feature, context=None):
        return (
            "def candidate_change():\n"
            "    return 'candidate'\n"
        )

    def validate_patch(
        self,
        code,
        target_file,
    ):
        return True, "OK"

    def test_patch(
        self,
        original_code,
        patch_code,
        target_file,
    ):
        return True, "OK"


def make_proposal(target_file):
    return {
        "proposal_id": "proposal-020-e2-001",
        "status": "approved",
        "target_file": str(target_file),
        "verification_id": "canary-safety-v2",
        "spec": {
            "improvement": "Add candidate change.",
            "target_system": "general_system",
            "execution_mode": "unsupported",
        },
    }


def make_controller():
    verification_registry = (
        SelfImprovementVerificationRegistry(
            TRUSTED_VERIFICATION_DEFINITIONS
        )
    )

    return SelfModificationController(
        FakeUpgradeEngine(),
        verification_registry=verification_registry,
    )


def write_target(path):
    path.write_text(
        "def existing():\n"
        "    return 'original'\n",
        encoding="utf-8",
    )


def test_candidate_patch_is_actually_applied_in_sandbox(
    tmp_path,
):

    target = (
        tmp_path
        / "target_module.py"
    )

    write_target(target)

    controller = make_controller()

    candidate = controller.prepare_candidate(
        make_proposal(target)
    )

    workspace = (
        controller.create_isolated_snapshot(
            candidate
        )
    )

    result = controller.evaluate_candidate(
        candidate,
        [
            "python",
            "-c",
            (
                "from pathlib import Path; "
                "text=Path('target_module.py').read_text(); "
                "assert 'candidate_change' in text"
            ),
        ],
        workspace,
    )

    assert result[
        "status"
    ] == "candidate_validated"

    assert result[
        "tests"
    ]["passed"] is True

    assert result[
        "promotion"
    ]["allowed"] is False


def test_candidate_failure_is_detected_after_patch_application(
    tmp_path,
):

    target = (
        tmp_path
        / "target_module.py"
    )

    write_target(target)

    controller = make_controller()

    candidate = controller.prepare_candidate(
        make_proposal(target)
    )

    # Deliberately make the candidate patch invalid for the
    # sandbox regression without touching the live target.
    candidate["patch_code"] = (
        "def candidate_change():\n"
        "    return 'different'\n"
    )

    workspace = (
        controller.create_isolated_snapshot(
            candidate
        )
    )

    result = controller.evaluate_candidate(
        candidate,
        [
            "python",
            "-c",
            (
                "from pathlib import Path; "
                "text=Path('target_module.py').read_text(); "
                "assert 'THIS_STRING_MUST_NOT_EXIST' in text"
            ),
        ],
        workspace,
    )

    assert result[
        "status"
    ] == "candidate_failed"

    assert result[
        "tests"
    ]["passed"] is False

    assert result[
        "promotion"
    ]["allowed"] is False


def test_live_target_remains_original_after_successful_sandbox(
    tmp_path,
):

    target = (
        tmp_path
        / "target_module.py"
    )

    original = (
        "def existing():\n"
        "    return 'original'\n"
    )

    target.write_text(
        original,
        encoding="utf-8",
    )

    controller = make_controller()

    candidate = controller.prepare_candidate(
        make_proposal(target)
    )

    workspace = (
        controller.create_isolated_snapshot(
            candidate
        )
    )

    controller.evaluate_candidate(
        candidate,
        [
            "python",
            "-c",
            (
                "from pathlib import Path; "
                "assert 'candidate_change' in "
                "Path('target_module.py').read_text()"
            ),
        ],
        workspace,
    )

    assert target.read_text(
        encoding="utf-8"
    ) == original


def test_candidate_cannot_evaluate_without_candidate_ready(
    tmp_path,
):

    target = (
        tmp_path
        / "target_module.py"
    )

    write_target(target)

    controller = make_controller()

    candidate = controller.prepare_candidate(
        make_proposal(target)
    )

    candidate["status"] = (
        "candidate_failed"
    )

    workspace = (
        controller.create_isolated_snapshot(
            candidate
        )
    )

    with pytest.raises(
        ValueError,
        match="candidate_ready",
    ):
        controller.evaluate_candidate(
            candidate,
            [
                "python",
                "-c",
                "print('blocked')",
            ],
            workspace,
        )


def test_promotion_remains_disabled_after_evaluation(
    tmp_path,
):

    target = (
        tmp_path
        / "target_module.py"
    )

    write_target(target)

    controller = make_controller()

    candidate = controller.prepare_candidate(
        make_proposal(target)
    )

    workspace = (
        controller.create_isolated_snapshot(
            candidate
        )
    )

    result = controller.evaluate_candidate(
        candidate,
        [
            "python",
            "-c",
            (
                "from pathlib import Path; "
                "assert 'candidate_change' in "
                "Path('target_module.py').read_text()"
            ),
        ],
        workspace,
    )

    assert result[
        "status"
    ] == "candidate_validated"

    assert result[
        "promotion"
    ]["allowed"] is False

    assert "promote" not in result
    assert "production" not in result