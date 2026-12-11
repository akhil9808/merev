from pathlib import Path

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


def make_proposal(
    target_file,
):
    return {
        "proposal_id": "proposal-020-001",
        "status": "approved",
        "target_file": str(
            target_file
        ),
        "verification_id": "canary-safety-v2",
        "spec": {
            "improvement": (
                "Improve the research workflow."
            ),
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

def test_approved_proposal_becomes_candidate(tmp_path):

    target = (
        tmp_path
        / "target_module.py"
    )

    target.write_text(
        "def existing():\n"
        "    return True\n",
        encoding="utf-8",
    )

    controller = (
        make_controller()
    )

    candidate = (
        controller.prepare_candidate(
            make_proposal(target)
        )
    )

    assert candidate[
        "status"
    ] == "candidate_ready"

    assert candidate[
        "proposal_id"
    ] == "proposal-020-001"

    assert candidate[
        "target_file"
    ] == str(target.resolve())

    assert candidate[
        "validation"
    ] == {
        "static": True,
        "compile_test": True,
    }

    assert candidate[
        "execution_mode"
    ] == "unsupported"

    assert candidate[
        "promotion"
    ]["allowed"] is False


def test_controller_does_not_modify_live_target(
    tmp_path,
):

    target = (
        tmp_path
        / "target_module.py"
    )

    original = (
        "def existing():\n"
        "    return True\n"
    )

    target.write_text(
        original,
        encoding="utf-8",
    )

    controller = (
        make_controller()
    )

    controller.prepare_candidate(
        make_proposal(target)
    )

    assert target.read_text(
        encoding="utf-8"
    ) == original


def test_unapproved_proposal_is_rejected(
    tmp_path,
):

    target = (
        tmp_path
        / "target_module.py"
    )

    target.write_text(
        "def existing():\n"
        "    return True\n",
        encoding="utf-8",
    )

    proposal = make_proposal(
        target
    )

    proposal["status"] = (
        "pending_review"
    )

    controller = (
        make_controller()
    )

    with pytest.raises(
        ValueError,
        match="must be approved",
    ):
        controller.prepare_candidate(
            proposal
        )


def test_missing_target_file_is_rejected(
    tmp_path,
):

    controller = (
        make_controller()
    )

    proposal = make_proposal(
        tmp_path
        / "missing.py"
    )

    with pytest.raises(
        FileNotFoundError,
    ):
        controller.prepare_candidate(
            proposal
        )


def test_missing_explicit_target_file_is_rejected():

    controller = (
        make_controller()
    )

    proposal = {
        "proposal_id": "proposal-020-002",
        "status": "approved",
        "spec": {
            "improvement": (
                "Improve research."
            ),
            "execution_mode": "unsupported",
        },
    }

    with pytest.raises(
        ValueError,
        match="explicit target_file",
    ):
        controller.prepare_candidate(
            proposal
        )


def test_execution_authority_is_never_granted(
    tmp_path,
):

    target = (
        tmp_path
        / "target_module.py"
    )

    target.write_text(
        "def existing():\n"
        "    return True\n",
        encoding="utf-8",
    )

    controller = (
        make_controller()
    )

    candidate = (
        controller.prepare_candidate(
            make_proposal(target)
        )
    )

    assert candidate[
        "promotion"
    ]["allowed"] is False

    assert "promote" not in candidate
    assert "execute" not in candidate


def test_isolated_snapshot_contains_original_only(
    tmp_path,
):

    target = (
        tmp_path
        / "target_module.py"
    )

    original = (
        "def existing():\n"
        "    return True\n"
    )

    target.write_text(
        original,
        encoding="utf-8",
    )

    controller = (
        make_controller()
    )

    candidate = (
        controller.prepare_candidate(
            make_proposal(target)
        )
    )

    workspace = (
        controller.create_isolated_snapshot(
            candidate
        )
    )

    snapshot = (
        Path(workspace)
        / target.name
    )

    assert snapshot.read_text(
        encoding="utf-8"
    ) == original

    assert target.read_text(
        encoding="utf-8"
    ) == original