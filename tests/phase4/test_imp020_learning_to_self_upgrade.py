from pathlib import Path

from core.self_improvement.improvement_proposal_store import (
    ImprovementProposalStore,
)

from core.self_improvement.self_modification_controller import (
    SelfModificationController,
)

from core.self_improvement.self_modification_mutation_authority import (
    SelfModificationMutationAuthority,
)

from core.self_improvement.self_improvement_verification_executor import (
    SelfImprovementVerificationExecutor,
)
from core.self_improvement.self_improvement_verification_registry import (
    SelfImprovementVerificationRegistry,
)
from core.self_improvement.trusted_verification_definitions import (
    TRUSTED_VERIFICATION_DEFINITIONS,
)

from core.self_improvement.self_upgrade_orchestrator import (
    SelfUpgradeOrchestrator,
)

from core.self_improvement.self_modification_promotion import (
    SelfModificationPromotionGate,
)


class DeterministicUpgradeEngine:

    def generate_code(
        self,
        feature,
        context=None,
    ):
        return (
            "\n\n"
            "def canary_status():\n"
            "    return 'orchestrated'\n"
        )

    def validate_patch(
        self,
        code,
        target_file,
    ):
        compile(
            code,
            target_file,
            "exec",
        )

        return True, "validated"

    def test_patch(
        self,
        original_code,
        patch_code,
        target_file,
    ):
        compile(
            original_code,
            target_file,
            "exec",
        )

        compile(
            patch_code,
            target_file,
            "exec",
        )

        return True, "compiled"


def make_approved_learning(
    target_file,
):
    return {
        "type":
            "experience_lesson",
        "candidate_id":
            "learning-020-j-001",
        "lesson":
            "Observed that the canary workflow can "
            "be upgraded safely.",
        "subject":
            "self-upgrade canary",
        "supporting_experience_ids": [
            "experience-j1",
            "experience-j2",
            "experience-j3",
        ],
        "sample_size":
            3,
        "success_count":
            3,
        "failure_count":
            0,
        "success_rate":
            1.0,
        "confidence_score":
            90,
        "status":
            "approved",
        "source":
            "episodic_experience",
        "target_file":
            str(target_file),
    }


def make_proposal(
    target_file,
):
    return {
        "proposal_id":
            "proposal-020-j-001",
        "status":
            "approved",
        "proposal_kind":
            "experience_improvement",
        "source":
            "approved_experience_lesson",
        "target_file":
            str(target_file),
        "verification_id":
            "canary-safety-v2",
        "spec": {
            "improvement":
                "Upgrade the controlled canary "
                "based on approved learning.",
            "target_system":
                "self_upgrade_canary",
            "execution_mode":
                "unsupported",
        },
        "evidence": {
            "candidate_id":
                "learning-020-j-001",
            "sample_size":
                3,
            "confidence_score":
                90,
        },
    }


def test_learning_to_live_canary_rehearsal(
    tmp_path,
):

    target = (
        tmp_path
        / "self_upgrade_canary.py"
    )

    target.write_text(
        (
            'def canary_status():\n'
            '    return "baseline"\n'
        ),
        encoding="utf-8",
    )

    original = target.read_text(
        encoding="utf-8"
    )

    # --------------------------------------------------------
    # LEARNING
    # --------------------------------------------------------

    lesson = make_approved_learning(
        target
    )

    assert lesson[
        "status"
    ] == "approved"

    # --------------------------------------------------------
    # PROPOSAL
    # --------------------------------------------------------

    verification_registry = SelfImprovementVerificationRegistry(
        TRUSTED_VERIFICATION_DEFINITIONS
    )
    verification_executor = SelfImprovementVerificationExecutor(
        verification_registry
    )

    store = ImprovementProposalStore(
        str(
            tmp_path
            / "proposals.json"
        ),
        verification_registry=verification_registry,
    )

    stored = store.add(
        make_proposal(target)
    )

    assert stored[
        "status"
    ] == "pending_review"

    approved = store.approve(
        stored[
            "proposal_id"
        ],
        "controlled J rehearsal",
        verification_id="canary-safety-v2",
    )

    assert approved[
        "status"
    ] == "approved"

    # --------------------------------------------------------
    # CANDIDATE
    # --------------------------------------------------------

    controller = SelfModificationController(
        DeterministicUpgradeEngine(),
        verification_registry=verification_registry,
    )

    authority = SelfModificationMutationAuthority(
        str(
            tmp_path
            / "backups"
        ),
        rehearsal=True,
    )

    gate = SelfModificationPromotionGate(
        authority,
        verification_executor=verification_executor,
    )

    orchestrator = SelfUpgradeOrchestrator(
        controller,
        gate,
        verification_executor,
    )

    candidate = orchestrator.prepare(
        approved
    )

    assert candidate[
        "status"
    ] == "candidate_ready"

    # --------------------------------------------------------
    # SANDBOX
    # --------------------------------------------------------

    workspace = (
        controller.create_isolated_snapshot(
            candidate
        )
    )

    evaluation = orchestrator.evaluate(
        candidate,
        [
            "python",
            "-c",
            (
                "from pathlib import Path; "
                "text=Path('self_upgrade_canary.py')"
                ".read_text(); "
                "assert 'return \\'orchestrated\\'' "
                "in text"
            ),
        ],
        workspace,
    )

    assert evaluation[
        "status"
    ] == "candidate_validated"

    # --------------------------------------------------------
    # PROMOTION
    # --------------------------------------------------------

    promotable = dict(
        candidate
    )

    promotable[
        "status"
    ] = "candidate_validated"

    promotable[
        "promotion"
    ] = {
        "allowed":
            True,
    }

    request = (
        orchestrator.request_promotion(
            promotable,
            "controlled J rehearsal",
        )
    )

    result = orchestrator.promote(
        request,
        "approve",
    )

    assert result[
        "promoted"
    ] is True

    # --------------------------------------------------------
    # POST-UPGRADE VALIDATION
    # --------------------------------------------------------

    live = target.read_text(
        encoding="utf-8"
    )

    compile(
        live,
        str(target),
        "exec",
    )

    assert (
        "return 'orchestrated'"
        in live
    )

    # --------------------------------------------------------
    # ROLLBACK
    # --------------------------------------------------------

    rollback = (
        orchestrator.rollback(
            request
        )
    )

    assert rollback[
        "rolled_back"
    ] is True

    assert (
        target.read_text(
            encoding="utf-8"
        )
        == original
    )
