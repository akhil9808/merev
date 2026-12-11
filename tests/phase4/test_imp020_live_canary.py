from pathlib import Path
import hashlib

from core.self_improvement.self_improvement_verification_registry import (
    SelfImprovementVerificationRegistry,
)
from core.self_improvement.self_improvement_verification_executor import (
    SelfImprovementVerificationExecutor,
)
from core.self_improvement.trusted_verification_definitions import (
    TRUSTED_VERIFICATION_DEFINITIONS,
)
from core.self_improvement.self_modification_controller import (
    SelfModificationController,
)

from core.self_improvement.self_modification_mutation_authority import (
    SelfModificationMutationAuthority,
)

from core.self_improvement.self_modification_promotion import (
    SelfModificationPromotionGate,
)

from core.self_improvement.self_modification_policy import (
    SelfModificationPolicy,
)


class CanaryUpgradeEngine:

    def generate_code(
        self,
        feature,
        context=None,
    ):
        return (
            "\n\n"
            "def canary_status():\n"
            "    return 'upgraded'\n"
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


def make_proposal(
    target_file,
):
    return {
        "proposal_id":
            "proposal-live-canary-001",
        "status":
            "approved",
        "verification_id":
            "canary-safety-v2",
        "target_file":
            str(target_file),
        "spec": {
            "improvement":
                "Upgrade harmless canary behavior.",
            "target_system":
                "self_upgrade_canary",
            "execution_mode":
                "unsupported",
        },
    }


def make_request(
    candidate,
):
    from core.self_improvement.self_modification_promotion import (
        PromotionRequest,
    )

    return PromotionRequest(
        candidate_id=
            candidate["candidate_id"],
        proposal_id=
            candidate["proposal_id"],
        target_file=
            candidate["target_file"],
        reason=
            "controlled live canary",
        candidate=dict(candidate),
    )


def test_canary_is_explicitly_allowlisted():

    assert (
        "core/self_improvement/self_upgrade_canary.py"
        in SelfModificationPolicy.AUTO_UPGRADE_ALLOWLIST
    )


def test_canary_live_upgrade_and_rollback():

    root = Path(__file__).resolve().parents[2]

    target = (
        root
        / "core"
        / "self_improvement"
        / "self_upgrade_canary.py"
    )

    original = target.read_text(
        encoding="utf-8"
    )

    original_hash = hashlib.sha256(
        original.encode("utf-8")
    ).hexdigest()

    verification_registry = SelfImprovementVerificationRegistry(
        TRUSTED_VERIFICATION_DEFINITIONS
    )
    verification_executor = SelfImprovementVerificationExecutor(
        verification_registry
    )
    controller = SelfModificationController(
        CanaryUpgradeEngine(),
        verification_registry=verification_registry,
    )

    candidate = controller.prepare_candidate(
        make_proposal(target)
    )

    workspace = controller.create_isolated_snapshot(
        candidate
    )

    evaluation = controller.evaluate_candidate(
        candidate,
        [
            "python",
            "-c",
            (
                "from pathlib import Path; "
                "text=Path('self_upgrade_canary.py')"
                ".read_text(); "
                "assert 'return \\'upgraded\\'' "
                "in text"
            ),
        ],
        workspace,
    )

    assert (
        evaluation["status"]
        == "candidate_validated"
    )

    promotable = dict(
        candidate
    )

    promotable["status"] = (
        "candidate_validated"
    )

    promotable["promotion"] = {
        "allowed": True,
    }

    promotable["original_sha256"] = (
        original_hash
    )

    authority = (
        SelfModificationMutationAuthority(
            rehearsal=False
        )
    )

    gate = (
        SelfModificationPromotionGate(
            authority,
            verification_executor=verification_executor,
        )
    )

    request = gate.request(
        promotable,
        "controlled live canary",
    )

    result = gate.promote(
        request,
        "approve",
    )

    assert result[
        "promoted"
    ] is True

    live = target.read_text(
        encoding="utf-8"
    )

    assert (
        "return 'upgraded'"
        in live
    )

    compile(
        live,
        str(target),
        "exec",
    )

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


def test_protected_target_still_denied():

    root = Path(__file__).resolve().parents[2]

    blocked = (
        root
        / "core"
        / "memory"
        / "memory_hub.py"
    )

    assert SelfModificationPolicy.is_protected(
        str(blocked)
    )

    assert not SelfModificationPolicy.is_auto_upgrade_allowed(
        str(blocked)
    )
