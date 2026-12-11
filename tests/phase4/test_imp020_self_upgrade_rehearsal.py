from pathlib import Path
from tempfile import TemporaryDirectory

import hashlib
import pytest

from core.self_improvement.self_modification_controller import (
    SelfModificationController,
)

from core.self_improvement.self_modification_mutation_authority import (
    SelfModificationMutationAuthority,
)

from core.self_improvement.self_modification_promotion import (
    SelfModificationPromotionGate,
)

from core.self_improvement.self_improvement_verification_registry import (
    SelfImprovementVerificationRegistry,
)
from core.self_improvement.self_improvement_verification_executor import (
    SelfImprovementVerificationExecutor,
)
from core.self_improvement.trusted_verification_definitions import (
    TRUSTED_VERIFICATION_DEFINITIONS,
)

def make_verification_registry():
    return SelfImprovementVerificationRegistry(
        TRUSTED_VERIFICATION_DEFINITIONS
    )


def make_verification_executor():
    return SelfImprovementVerificationExecutor(
        make_verification_registry()
    )

from core.self_improvement.improvement_proposal_store import (
    ImprovementProposalStore,
)


class DeterministicUpgradeEngine:

    def generate_code(
        self,
        feature,
        context=None,
    ):
        return (
            "def nexora_candidate_improvement():\n"
            "    return 'validated-improvement'\n"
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

        return True, "static validation passed"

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

        return True, "compile validation passed"


def make_approved_proposal(
    target_file,
):
    return {
        "proposal_id": (
            "proposal-020-h1-001"
        ),
        "status": "approved",
        "verification_id": "canary-safety-v2",
        "proposal_kind": (
            "experience_improvement"
        ),
        "source": (
            "approved_experience_lesson"
        ),
        "target_file": str(
            target_file
        ),
        "spec": {
            "improvement": (
                "Add a deterministic candidate "
                "improvement for rehearsal."
            ),
            "target_system": (
                "general_system"
            ),
            "execution_mode": (
                "unsupported"
            ),
        },
        "evidence": {
            "candidate_id": (
                "lesson-020-h1-001"
            ),
            "supporting_experience_ids": [
                "e1",
                "e2",
                "e3",
            ],
            "sample_size": 3,
            "confidence_score": 80,
        },
    }


def make_candidate_controller():
    return SelfModificationController(
        DeterministicUpgradeEngine(),
        verification_registry=make_verification_registry(),
    )


def create_target(tmpdir):
    target = (
        Path(tmpdir)
        / "target_module.py"
    )

    target.write_text(
        (
            "def existing_function():\n"
            "    return 'original'\n"
        ),
        encoding="utf-8",
    )

    return target


def make_mutation_authority(tmpdir):
    return SelfModificationMutationAuthority(
        str(
            Path(tmpdir)
            / "backups"
        ),
        rehearsal=True,
    )

def make_promotion_gate(
    authority,
):
    return SelfModificationPromotionGate(
        authority,
        verification_executor=make_verification_executor(),
    )


def test_full_successful_self_upgrade_rehearsal():

    with TemporaryDirectory() as tmpdir:

        target = create_target(
            tmpdir
        )

        original = target.read_text(
            encoding="utf-8"
        )

        # --------------------------------------------------
        # STEP 1 Ã¢â‚¬â€ APPROVED PROPOSAL
        # --------------------------------------------------

        proposal = make_approved_proposal(
            target
        )

        assert proposal[
            "status"
        ] == "approved"

        # --------------------------------------------------
        # STEP 2 Ã¢â‚¬â€ PERSIST PROPOSAL
        # --------------------------------------------------

        store = ImprovementProposalStore(
            str(
                Path(tmpdir)
                / "proposals.json"
            ),
            verification_registry=make_verification_registry(),
        )

        persisted = store.add(
            proposal
        )

        assert persisted[
            "status"
        ] == "pending_review"

        reviewed = store.approve(
            proposal[
                "proposal_id"
            ],
            "rehearsal approval",
            verification_id="canary-safety-v2",
        )

        assert reviewed[
            "status"
        ] == "approved"

        # --------------------------------------------------
        # STEP 3 Ã¢â‚¬â€ PREPARE CANDIDATE
        # --------------------------------------------------

        controller = (
            make_candidate_controller()
        )

        candidate = (
            controller.prepare_candidate(
                reviewed
            )
        )

        assert candidate[
            "status"
        ] == "candidate_ready"

        assert candidate[
            "promotion"
        ]["allowed"] is False

        # --------------------------------------------------
        # STEP 4 Ã¢â‚¬â€ REAL SANDBOX EVALUATION
        # --------------------------------------------------

        workspace = (
            controller.create_isolated_snapshot(
                candidate
            )
        )

        evaluation = (
            controller.evaluate_candidate(
                candidate,
                [
                    "python",
                    "-c",
                    (
                        "from pathlib import Path; "
                        "text=Path('target_module.py')"
                        ".read_text(); "
                        "assert "
                        "'nexora_candidate_improvement' "
                        "in text"
                    ),
                ],
                workspace,
            )
        )

        assert evaluation[
            "status"
        ] == "candidate_validated"

        assert evaluation[
            "tests"
        ]["passed"] is True

        assert evaluation[
            "promotion"
        ]["allowed"] is False

        # --------------------------------------------------
        # STEP 5 Ã¢â‚¬â€ ENABLE EXPLICIT PROMOTION AUTHORITY
        # --------------------------------------------------

        candidate_for_promotion = dict(
            candidate
        )

        candidate_for_promotion[
            "status"
        ] = "candidate_validated"

        candidate_for_promotion[
            "promotion"
        ] = {
            "allowed": True
        }

        # Candidate hash must still match live target.
        candidate_for_promotion[
            "original_sha256"
        ] = hashlib.sha256(
            original.encode(
                "utf-8"
            )
        ).hexdigest()

        # --------------------------------------------------
        # STEP 6 Ã¢â‚¬â€ PROMOTION REQUEST
        # --------------------------------------------------

        authority = (
            make_mutation_authority(
                tmpdir
            )
        )

        gate = make_promotion_gate(
            authority
        )

        request = gate.request(
            candidate_for_promotion,
            "controlled rehearsal",
        )

        assert request.candidate[
            "candidate_id"
        ] == candidate[
            "candidate_id"
        ]

        # --------------------------------------------------
        # STEP 7 Ã¢â‚¬â€ EXPLICIT AUTHORIZATION
        # --------------------------------------------------

        result = gate.promote(
            request,
            "approve",
        )

        assert result[
            "promoted"
        ] is True

        assert result[
            "status"
        ] == "promoted"

        # --------------------------------------------------
        # STEP 8 Ã¢â‚¬â€ LIVE TEMP TARGET CHANGED
        # --------------------------------------------------

        promoted = target.read_text(
            encoding="utf-8"
        )

        assert (
            "nexora_candidate_improvement"
            in promoted
        )

        assert promoted != original

        # --------------------------------------------------
        # STEP 9 Ã¢â‚¬â€ POST-PROMOTION VALIDATION
        # --------------------------------------------------

        compile(
            promoted,
            str(target),
            "exec",
        )

        # --------------------------------------------------
        # STEP 10 Ã¢â‚¬â€ ROLLBACK
        # --------------------------------------------------

        rollback = gate.rollback(
            request
        )

        assert rollback[
            "rolled_back"
        ] is True

        restored = target.read_text(
            encoding="utf-8"
        )

        assert restored == original


def test_failed_post_promotion_state_can_be_rolled_back():

    with TemporaryDirectory() as tmpdir:

        target = create_target(
            tmpdir
        )

        original = target.read_text(
            encoding="utf-8"
        )

        controller = (
            make_candidate_controller()
        )

        proposal = make_approved_proposal(
            target
        )

        candidate = (
            controller.prepare_candidate(
                proposal
            )
        )

        # Evaluation must pass before promotion.
        workspace = (
            controller.create_isolated_snapshot(
                candidate
            )
        )

        evaluation = (
            controller.evaluate_candidate(
                candidate,
                [
                    "python",
                    "-c",
                    (
                        "from pathlib import Path; "
                        "assert "
                        "'nexora_candidate_improvement' "
                        "in "
                        "Path('target_module.py')"
                        ".read_text()"
                    ),
                ],
                workspace,
            )
        )

        assert evaluation[
            "status"
        ] == "candidate_validated"

        promotable = dict(
            candidate
        )

        promotable[
            "status"
        ] = "candidate_validated"

        promotable[
            "promotion"
        ] = {
            "allowed": True
        }

        promotable[
            "original_sha256"
        ] = hashlib.sha256(
            original.encode(
                "utf-8"
            )
        ).hexdigest()

        authority = (
            make_mutation_authority(
                tmpdir
            )
        )

        gate = make_promotion_gate(
            authority
        )

        request = gate.request(
            promotable,
            "rollback rehearsal",
        )

        promoted = gate.promote(
            request,
            "approve",
        )

        assert promoted[
            "promoted"
        ] is True

        # Simulate a post-promotion failure.
        target.write_text(
            "def broken(:\n"
            "    return True\n",
            encoding="utf-8",
        )

        with pytest.raises(
            SyntaxError
        ):
            compile(
                target.read_text(
                    encoding="utf-8"
                ),
                str(target),
                "exec",
            )

        rollback = gate.rollback(
            request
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


def test_failed_candidate_never_reaches_promotion():

    with TemporaryDirectory() as tmpdir:

        target = create_target(
            tmpdir
        )

        controller = (
            make_candidate_controller()
        )

        candidate = (
            controller.prepare_candidate(
                make_approved_proposal(
                    target
                )
            )
        )

        workspace = (
            controller.create_isolated_snapshot(
                candidate
            )
        )

        result = (
            controller.evaluate_candidate(
                candidate,
                [
                    "python",
                    "-c",
                    "raise SystemExit(7)",
                ],
                workspace,
            )
        )

        assert result[
            "status"
        ] == "candidate_failed"

        assert result[
            "promotion"
        ]["allowed"] is False

        authority = (
            make_mutation_authority(
                tmpdir
            )
        )

        gate = make_promotion_gate(
            authority
        )

        bad_candidate = dict(
            candidate
        )

        bad_candidate[
            "status"
        ] = result[
            "status"
        ]

        with pytest.raises(
            ValueError,
            match="candidate_validated",
        ):
            gate.request(
                bad_candidate
            )

        assert target.read_text(
            encoding="utf-8"
        ).startswith(
            "def existing_function"
        )
