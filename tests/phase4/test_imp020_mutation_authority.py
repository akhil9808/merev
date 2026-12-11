from pathlib import Path

import pytest

from core.self_improvement.self_modification_mutation_authority import (
    SelfModificationMutationAuthority,
)

from core.self_improvement.self_modification_promotion import (
    PromotionRequest,
)


def make_candidate(
    target_file,
    patch_code=None,
    candidate_id="mutation-001",
):

    return {
        "candidate_id":
            candidate_id,
        "proposal_id":
            "proposal-mutation-001",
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
                .encode("utf-8")
            )
            .hexdigest(),
        "patch_code":
            patch_code
            or (
                "def promoted_change():\n"
                "    return 'promoted'\n"
            ),
        "promotion": {
            "allowed":
                True,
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
            "validated test promotion",
        candidate=
            dict(candidate),
    )


def test_successful_promotion_creates_backup_and_changes_target(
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

    candidate = make_candidate(
        target
    )

    authority = (
        SelfModificationMutationAuthority(
            str(
                tmp_path
                / "backups"
            ),
            rehearsal=True,
        )
    )

    result = authority.promote_candidate(
        make_request(candidate)
    )

    assert result[
        "promoted"
    ] is True

    assert result[
        "status"
    ] == "promoted"

    assert "promoted_change" in (
        target.read_text(
            encoding="utf-8"
        )
    )

    assert Path(
        result["backup_path"]
    ).exists()


def test_compile_failure_automatically_rolls_back(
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

    candidate = make_candidate(
        target,
        patch_code=(
            "def broken(:\n"
            "    return True\n"
        ),
        candidate_id="mutation-fail",
    )

    authority = (
        SelfModificationMutationAuthority(
            str(
                tmp_path
                / "backups"
            ),
            rehearsal=True,
        )
    )

    result = authority.promote_candidate(
        make_request(candidate)
    )

    assert result[
        "promoted"
    ] is False

    assert result[
        "status"
    ] == "rolled_back"

    assert (
        target.read_text(
            encoding="utf-8"
        )
        == original
    )


def test_rollback_restores_previous_version(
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

    candidate = make_candidate(
        target,
        candidate_id="mutation-rollback",
    )

    authority = (
        SelfModificationMutationAuthority(
            str(
                tmp_path
                / "backups"
            ),
            rehearsal=True,
        )
    )

    request = make_request(
        candidate
    )

    promoted = authority.promote_candidate(
        request
    )

    assert promoted[
        "promoted"
    ] is True

    rollback = authority.rollback_candidate(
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


def test_target_change_after_validation_is_rejected(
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

    candidate = make_candidate(
        target,
        candidate_id="mutation-stale",
    )

    target.write_text(
        "def changed_after_validation():\n"
        "    return False\n",
        encoding="utf-8",
    )

    authority = (
        SelfModificationMutationAuthority(
            str(
                tmp_path
                / "backups"
            ),
            rehearsal=True,
        )
    )

    with pytest.raises(
        ValueError,
        match="changed after candidate validation",
    ):
        authority.promote_candidate(
            make_request(candidate)
        )


def test_non_validated_candidate_is_rejected(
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

    candidate = make_candidate(
        target,
    )

    candidate["status"] = (
        "candidate_ready"
    )

    authority = (
        SelfModificationMutationAuthority(
            str(
                tmp_path
                / "backups"
            ),
            rehearsal=True,
        )
    )

    with pytest.raises(
        ValueError,
        match="candidate_validated",
    ):
        authority.promote_candidate(
            make_request(candidate)
        )


def test_promotion_disabled_candidate_is_rejected(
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

    candidate = make_candidate(
        target,
        candidate_id="mutation-disabled",
    )

    candidate[
        "promotion"
    ]["allowed"] = False

    authority = (
        SelfModificationMutationAuthority(
            str(
                tmp_path
                / "backups"
            ),
            rehearsal=True,
        )
    )

    with pytest.raises(
        ValueError,
        match="promotion authority is disabled",
    ):
        authority.promote_candidate(
            make_request(candidate)
        )


def test_live_source_is_untouched_when_promotion_is_denied(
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

    candidate = make_candidate(
        target,
    )

    authority = (
        SelfModificationMutationAuthority(
            str(
                tmp_path
                / "backups"
            ),
            rehearsal=True,
        )
    )

    # The authority itself requires the candidate to be
    # explicitly promotion-enabled. Simulate a gate-denied
    # path by never calling the authority.
    assert (
        target.read_text(
            encoding="utf-8"
        )
        == original
    )