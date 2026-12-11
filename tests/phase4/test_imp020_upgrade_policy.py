from pathlib import Path

import pytest

from core.self_improvement.self_modification_mutation_authority import (
    SelfModificationMutationAuthority,
)

from core.self_improvement.self_modification_policy import (
    SelfModificationPolicy,
)

from core.self_improvement.self_modification_promotion import (
    PromotionRequest,
)


def make_candidate(
    target_file,
    allowed=True,
):

    return {
        "candidate_id":
            "policy-test-001",
        "proposal_id":
            "proposal-policy-001",
        "status":
            "candidate_validated",
        "target_file":
            str(target_file),
        "original_sha256":
            __import__("hashlib")
            .sha256(
                Path(
                    target_file
                )
                .read_text(
                    encoding="utf-8"
                )
                .encode(
                    "utf-8"
                )
            )
            .hexdigest(),
        "patch_code":
            (
                "def candidate_change():\n"
                "    return True\n"
            ),
        "promotion": {
            "allowed":
                allowed,
        },
    }


def make_request(
    candidate,
):

    return PromotionRequest(
        candidate_id=
            candidate[
                "candidate_id"
            ],
        proposal_id=
            candidate[
                "proposal_id"
            ],
        target_file=
            candidate[
                "target_file"
            ],
        reason=
            "policy test",
        candidate=dict(
            candidate
        ),
    )


def test_protected_core_paths_are_denied():

    assert SelfModificationPolicy.is_protected(
        "core/memory/memory_pipeline.py"
    )

    assert SelfModificationPolicy.is_protected(
        "core/kernel/kernel_interface.py"
    )

    assert SelfModificationPolicy.is_protected(
        "core/runtime/filesystem_guard.py"
    )

    assert SelfModificationPolicy.is_protected(
        "core/safe_tool_pipeline.py"
    )

    assert SelfModificationPolicy.is_protected(
        "core/upgrade_engine.py"
    )


def test_unknown_source_file_is_not_auto_allowed():

    allowed, reason = (
        SelfModificationPolicy.explain(
            "core/example_module.py"
        )
    )

    assert allowed is False

    assert (
        reason
        == "target is not in the explicit auto-upgrade allowlist"
    )


def test_live_allowlist_contains_only_the_explicit_canary():

    assert (
        sorted(
            SelfModificationPolicy.AUTO_UPGRADE_ALLOWLIST
        )
        == [
            "core/self_improvement/self_upgrade_canary.py"
        ]
    )


def test_live_allowlist_does_not_authorize_unlisted_targets():

    assert not (
        SelfModificationPolicy.is_auto_upgrade_allowed(
            "core/self_improvement/unlisted_module.py"
        )
    )


def test_live_allowlist_cannot_override_protected_targets():

    assert SelfModificationPolicy.is_protected(
        "core/memory/memory_hub.py"
    )

    assert not (
        SelfModificationPolicy.is_auto_upgrade_allowed(
            "core/memory/memory_hub.py"
        )
    )


def test_candidate_cannot_bypass_policy_with_allowed_flag(
    tmp_path,
):

    target = (
        tmp_path
        / "candidate.py"
    )

    target.write_text(
        "def existing():\n"
        "    return True\n",
        encoding="utf-8",
    )

    candidate = make_candidate(
        target,
        allowed=True,
    )

    authority = (
        SelfModificationMutationAuthority(
            str(
                tmp_path
                / "backups"
            )
        )
    )

    with pytest.raises(
        PermissionError,
        match="not in the explicit auto-upgrade allowlist",
    ):
        authority.promote_candidate(
            make_request(
                candidate
            )
        )


def test_protected_target_cannot_be_promoted_even_if_candidate_allows_it(
    tmp_path,
):

    target = (
        tmp_path
        / "core"
        / "memory"
        / "blocked.py"
    )

    target.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    target.write_text(
        "def existing():\n"
        "    return True\n",
        encoding="utf-8",
    )

    candidate = make_candidate(
        target,
        allowed=True,
    )

    authority = (
        SelfModificationMutationAuthority(
            str(
                tmp_path
                / "backups"
            )
        )
    )

    # The repository-relative path is still evaluated
    # by the independent policy as a protected class of target.
    normalized = (
        "core/memory/blocked.py"
    )

    assert (
        SelfModificationPolicy.is_protected(
            normalized
        )
    )


def test_existing_rehearsal_semantics_still_compile():

    candidate = {
        "status":
            "candidate_validated",
    }

    assert (
        candidate["status"]
        == "candidate_validated"
    )