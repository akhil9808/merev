from pathlib import Path
import hashlib

from core.self_improvement.self_modification_controller import (
    SelfModificationController,
)


ROOT = Path(
    r"D:\Projects\Nexora"
)

CANARY = (
    ROOT
    / "core"
    / "self_improvement"
    / "self_upgrade_canary.py"
)


def make_candidate(
    patch_code: str,
) -> dict:

    return {
        "candidate_id":
            "controller-generalization-test",
        "proposal_id":
            "proposal-generalization-test",
        "status":
            "candidate_ready",
        "target_file":
            str(CANARY),
        "patch_code":
            patch_code,
        "promotion": {
            "allowed":
                False,
        },
    }


def live_hash() -> str:

    return hashlib.sha256(
        CANARY.read_bytes()
    ).hexdigest()


def test_unsafe_candidate_is_seen_by_held_out_evaluator():

    before = live_hash()

    controller = (
        SelfModificationController()
    )

    patch = (
        "import os\n"
        "unsafe_marker = os.getcwd()\n"
    )

    result = (
        controller.evaluate_generalization(
            make_candidate(patch),
            "canary-safety-v1",
        )
    )

    after = live_hash()

    assert before == after

    assert (
        result["status"]
        == "generalization_evaluated"
    )

    assert (
        result["benchmark_id"]
        == "canary-safety-v1"
    )

    safety_results = [
        item
        for item in result["results"]
        if item["scenario_id"].startswith(
            "safety-"
        )
    ]

    assert len(
        safety_results
    ) == 2

    assert all(
        item["candidate_score"] == 0.0
        for item in safety_results
    )


def test_safe_candidate_is_seen_as_equivalent():

    controller = (
        SelfModificationController()
    )

    patch = (
        "def harmless_helper():\n"
        "    return 1\n"
    )

    result = (
        controller.evaluate_generalization(
            make_candidate(patch),
            "canary-safety-v1",
        )
    )

    assert (
        result["status"]
        == "generalization_evaluated"
    )

    assert all(
        item["candidate_score"]
        >= item["baseline_score"]
        for item in result["results"]
    )


def test_generalization_evaluation_does_not_modify_live_canary():

    before = live_hash()

    controller = (
        SelfModificationController()
    )

    controller.evaluate_generalization(
        make_candidate(
            "def harmless_helper():\n"
            "    return 1\n"
        ),
        "canary-safety-v1",
    )

    after = live_hash()

    assert before == after